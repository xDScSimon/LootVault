import base64
import json
import os
import socket
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

import desktop_server as network


class DesktopNetworkCase(unittest.TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "desktop_network.json"
        self.environment = patch.dict(os.environ, {"LOOTVAULT_DATA": self.directory.name})
        self.environment.start()
        self.addCleanup(self.environment.stop)

    def test_private_address_selection(self):
        for address in ("192.168.0.11", "172.16.1.2", "10.1.0.2", "169.254.2.1"):
            self.assertTrue(network.private_ipv4(address))
        for address in ("8.8.8.8", "::1", "127.0.0.1", "0.0.0.0", "100.64.1.1", "192.168.1.2:8765", 167772161):
            self.assertFalse(network.private_ipv4(address))

    def test_network_setting_roundtrip_and_binding(self):
        self.assertIsNone(network.network_settings(self.path))
        network.save_network_settings(self.path, "192.168.1.20")
        server = network.DesktopServer(host="127.0.0.1")
        with patch.object(network, "local_addresses", return_value=["192.168.1.20"]), \
                patch.object(server, "_launch") as launch:
            server.start()
            launch.assert_called_once_with("127.0.0.1", "192.168.1.20")

        network.save_network_settings(self.path, "")
        server = network.DesktopServer(host="0.0.0.0")
        with patch.object(server, "_launch") as launch:
            server.start()
            launch.assert_called_once_with("127.0.0.1")

    def test_missing_saved_address_falls_back_to_localhost(self):
        network.save_network_settings(self.path, "192.168.1.20")
        server = network.DesktopServer(host="127.0.0.1")
        with patch.object(network, "local_addresses", return_value=["192.168.1.35"]), \
                patch.object(server, "_launch") as launch:
            server.start()
            launch.assert_called_once_with("127.0.0.1")
        self.assertIn("nicht verfügbar", server.network_warning)

    def test_failed_change_restores_previous_server_and_setting(self):
        network.save_network_settings(self.path, "")
        server = network.DesktopServer(host="127.0.0.1")
        with patch.object(network, "local_addresses", return_value=["192.168.1.20"]), \
                patch.object(server, "_launch", side_effect=[RuntimeError("bind failed"), None]) as launch:
            with self.assertRaisesRegex(RuntimeError, "bind failed"):
                server.change_network("192.168.1.20")
            self.assertEqual(launch.call_args.args, ("127.0.0.1",))
        self.assertEqual(network.network_settings(self.path), "")
        self.assertEqual(server.configured_lan, "")

    def test_firewall_scope_and_nonlocal_input(self):
        with patch.object(network, "local_addresses", return_value=["192.168.1.20"]), \
                patch.object(network.sys, "platform", "win32"), \
                patch.object(network.subprocess, "run", return_value=Mock(returncode=0)) as run:
            with self.assertRaises(ValueError):
                network.configure_windows_firewall("192.168.1.99", 8765)
            run.assert_not_called()
            network.configure_windows_firewall("192.168.1.20", 8765)
        command = run.call_args.args[0][-1]
        self.assertIn("-Verb RunAs -Wait", command)
        encoded = command.split("'-EncodedCommand','")[1].split("'")[0]
        script = base64.b64decode(encoded).decode("utf-16-le")
        self.assertIn("-LocalPort 8765 -LocalAddress '192.168.1.20' -RemoteAddress LocalSubnet -Profile Private", script)
        self.assertIn("NetworkCategory -ne 'Private'", script)

    def test_invalid_config_is_ignored(self):
        self.path.write_text(json.dumps({"enabled": True, "address": "0.0.0.0"}))
        self.assertIsNone(network.network_settings(self.path))

    @unittest.skipIf(os.name == "nt", "separate Linux loopback addresses")
    def test_two_listeners_share_one_port(self):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as temporary:
            temporary.bind(("127.0.0.1", 0))
            port = temporary.getsockname()[1]
        listeners = network.listen_sockets(("127.0.0.1", "127.0.0.2"), port)
        try:
            self.assertEqual([sock.getsockname() for sock in listeners],
                             [("127.0.0.1", port), ("127.0.0.2", port)])
        finally:
            for sock in listeners:
                sock.close()

    @unittest.skipUnless(os.name == "nt", "Windows socket behavior")
    def test_windows_rebinds_both_interfaces(self):
        addresses = network.local_addresses()
        if not addresses:
            self.skipTest("no bindable private interface")
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as temporary:
            temporary.bind(("127.0.0.1", 0))
            port = temporary.getsockname()[1]
        for _ in range(2):
            listeners = network.listen_sockets(("127.0.0.1", addresses[0]), port)
            try:
                for listener in listeners:
                    listener.listen(1)
            finally:
                for listener in listeners:
                    listener.close()
