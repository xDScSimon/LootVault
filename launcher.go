package main

import (
	"net"
	"os"
	"os/exec"
	"path/filepath"
	"strconv"
	"strings"
	"syscall"
	"time"
	"unsafe"
)

func msg(s string) {
	a, _ := syscall.UTF16PtrFromString(s)
	b, _ := syscall.UTF16PtrFromString("LOOTVAULT")
	syscall.NewLazyDLL("user32.dll").NewProc("MessageBoxW").Call(0, uintptr(unsafePointer(a)), uintptr(unsafePointer(b)), 0x40)
}
func unsafePointer(p *uint16) unsafe.Pointer { return unsafe.Pointer(p) }
func run(d string, log *os.File, name string, args ...string) error {
	c := exec.Command(name, args...)
	c.Dir = d
	c.Stdout = log
	c.Stderr = log
	c.SysProcAttr = &syscall.SysProcAttr{HideWindow: true, CreationFlags: 0x08000000}
	return c.Run()
}
func portBusy() bool {
	c, e := net.DialTimeout("tcp", "127.0.0.1:8765", time.Second)
	if e != nil {
		return false
	}
	c.Close()
	return true
}
func main() {
	p, e := os.Executable()
	if e != nil {
		return
	}
	d := filepath.Dir(p)
	if _, err := os.Stat(filepath.Join(d, ".update-in-progress")); err == nil {
		msg("LOOTVAULT-Update laeuft. Bitte nicht erneut starten. Siehe update.log bei Problemen.")
		return
	}
	os.Setenv("LOOTVAULT_LAUNCHER_PID", strconv.Itoa(os.Getpid()))
	log, e := os.OpenFile(filepath.Join(d, "launcher.log"), os.O_CREATE|os.O_APPEND|os.O_WRONLY, 0600)
	if e != nil {
		msg(e.Error())
		return
	}
	defer log.Close()
	if portBusy() {
		msg("Port 8765 ist bereits belegt (moeglicherweise eine alte LOOTVAULT-Version). Falls LOOTVAULT im Infobereich laeuft: dort das Tresor-Icon anklicken, um das Fenster wieder zu oeffnen. Sonst alten Server beenden oder Windows neu starten.")
		return
	}
	py := filepath.Join(d, ".venv", "Scripts", "python.exe")
	if _, e := os.Stat(py); e != nil {
		msg("Erster Start: Python-Umgebung wird eingerichtet. Bitte OK klicken. Der Vorgang benoetigt Internet.")
		base, e := exec.LookPath("py.exe")
		if e != nil {
			base, e = exec.LookPath("python.exe")
		}
		if e != nil {
			msg("Python 3.10+ installieren und zum PATH hinzufuegen.")
			return
		}
		if e = run(d, log, base, "-m", "venv", filepath.Join(d, ".venv")); e != nil {
			msg("Python-Installation fehlgeschlagen. Siehe launcher.log")
			return
		}
	}
	if _, e := os.Stat(filepath.Join(d, ".deps-v21")); e != nil {
		if e = run(d, log, py, "-m", "pip", "install", "-r", "requirements.txt"); e != nil {
			msg("Bibliotheken konnten nicht installiert werden. Siehe launcher.log")
			return
		}
		os.WriteFile(filepath.Join(d, ".deps-v21"), []byte("ok"), 0600)
	}
	if _, e := os.Stat(filepath.Join(d, ".deps-web-v215")); e != nil {
		if e = run(d, log, py, "-m", "pip", "install", "--timeout", "10", "--retries", "1", "-r", "requirements-web.txt"); e != nil {
			msg("Websuche konnte nicht eingerichtet werden. LOOTVAULT startet trotzdem. Bei Bedarf REPAIR_WEBSEARCH.bat ausfuehren.")
		} else {
			os.WriteFile(filepath.Join(d, ".deps-web-v215"), []byte("ok"), 0600)
		}
	}
	if _, e := os.Stat(filepath.Join(d, ".deps-desktop-v213")); e != nil {
		msg("Desktop-Erweiterung wird einmalig installiert. Bitte OK klicken.")
		if e = run(d, log, py, "-m", "pip", "install", "-r", "requirements-desktop.txt"); e != nil {
			msg("Desktop-Installation fehlgeschlagen. Siehe launcher.log")
			return
		}
		os.WriteFile(filepath.Join(d, ".deps-desktop-v213"), []byte("ok"), 0600)
	}
	ips := []string{}
	addrs, _ := net.InterfaceAddrs()
	for _, a := range addrs {
		if n, ok := a.(*net.IPNet); ok && n.IP.To4() != nil && !n.IP.IsLoopback() {
			ips = append(ips, "http://"+n.IP.String()+":8765")
		}
	}
	os.WriteFile(filepath.Join(d, "HANDY_ADRESSE.txt"), []byte(strings.Join(ips, "\r\n")), 0600)
	if e = run(d, log, "cmd.exe", "/d", "/c", "DESKTOP_LOOTVAULT.bat"); e != nil {
		msg("Desktop-Fenster konnte nicht gestartet werden. Siehe launcher.log.")
	}
}
