package main

import (
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"syscall"
	"time"
	"unsafe"
)

func msg(text string) {
	a, _ := syscall.UTF16PtrFromString(text)
	b, _ := syscall.UTF16PtrFromString("LOOTVAULT Updater")
	syscall.NewLazyDLL("user32.dll").NewProc("MessageBoxW").Call(0, uintptr(unsafe.Pointer(a)), uintptr(unsafe.Pointer(b)), 0x40030)
}
func main() {
	p, e := os.Executable()
	if e != nil {
		msg(e.Error())
		return
	}
	d := filepath.Dir(p)
	script := filepath.Join(d, "manual_update.py")
	if _, e = os.Stat(script); e != nil {
		msg("manual_update.py fehlt. Bitte das komplette Reparatur-ZIP in den LOOTVAULT-Ordner entpacken.")
		return
	}
	log, e := os.OpenFile(filepath.Join(d, "update.log"), os.O_CREATE|os.O_APPEND|os.O_WRONLY, 0600)
	if e != nil {
		msg(e.Error())
		return
	}
	defer log.Close()
	fmt.Fprintln(log, time.Now().Format(time.RFC3339), "Unabhaengige Updater-EXE gestartet")
	candidates := []string{filepath.Join(d, ".venv", "Scripts", "python.exe"), "py.exe", "python.exe"}
	for _, name := range candidates {
		path, e := exec.LookPath(name)
		if e != nil {
			continue
		}
		c := exec.Command(path, script)
		c.Dir = d
		c.Stdout = log
		c.Stderr = log
		c.SysProcAttr = &syscall.SysProcAttr{HideWindow: true, CreationFlags: 0x08000000}
		if e = c.Start(); e == nil {
			c.Process.Release()
			return
		}
		fmt.Fprintln(log, "Python-Start fehlgeschlagen:", e)
	}
	msg("Keine funktionierende Python-Installation gefunden. Python 3.10+ installieren. Details: update.log")
}
