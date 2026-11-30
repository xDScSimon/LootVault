package main

import (
	"crypto/sha256"
 "fmt"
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
func syncRequirements(d string, log *os.File, py, list string) error {
 content, err := os.ReadFile(filepath.Join(d, list))
 if err != nil { return err }
 digest := fmt.Sprintf("%x", sha256.Sum256(content))
 marker := filepath.Join(d, ".venv", list+".sha256")
 if previous, err := os.ReadFile(marker); err == nil && strings.TrimSpace(string(previous)) == digest { return nil }
 if err := run(d, log, py, "-m", "pip", "install", "--require-hashes", "--disable-pip-version-check", "-r", list); err != nil { return err }
 return os.WriteFile(marker, []byte(digest), 0600)
}

func pythonCommand(d string, log *os.File) (string, []string) {
 check := "import sys; sys.exit(0 if (3,10) <= sys.version_info[:2] < (3,14) else 1)"
 if path, err := exec.LookPath("py.exe"); err == nil {
  for _, version := range []string{"-3.12","-3.13","-3.11","-3.10"} {
   if run(d,log,path,version,"-c",check)==nil { return path, []string{version} }
  }
 }
 if path, err := exec.LookPath("python.exe"); err == nil && run(d,log,path,"-c",check)==nil { return path, nil }
 return "", nil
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
        base, args := pythonCommand(d, log)
        if base == "" {
            msg("Python 3.10 bis 3.13 (64 Bit) installieren. Empfohlen: Python 3.12 mit Tk.")
            return
        }
        args=append(args,"-m","venv",filepath.Join(d,".venv"))
        if e = run(d,log,base,args...); e != nil {
			msg("Python-Installation fehlgeschlagen. Siehe launcher.log")
			return
		}
	}
    if err := syncRequirements(d,log,py,"requirements.txt"); err != nil {
        msg("Grundbibliotheken konnten nicht eingerichtet werden. Siehe launcher.log.")
        return
    }
    if err := syncRequirements(d,log,py,"requirements-web.txt"); err != nil {
        msg("Optionale Websuche fehlt. REPAIR_WEBSEARCH.bat kann die Einrichtung wiederholen.")
    }
    if err := syncRequirements(d,log,py,"requirements-desktop.txt"); err != nil {
        msg("Desktop-Bibliotheken konnten nicht eingerichtet werden. Siehe launcher.log.")
        return
    }
	if e = run(d, log, "cmd.exe", "/d", "/c", "DESKTOP_LOOTVAULT.bat"); e != nil {
		msg("Desktop-Fenster konnte nicht gestartet werden. Siehe launcher.log.")
	}
}
