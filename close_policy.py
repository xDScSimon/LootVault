"""Desktop close choices; UI-independent for testing."""
YES, NO, CANCEL = 6, 7, 2

class ClosePolicy:
    def __init__(self, ask, hide, minimize, tray_ready):
        self.ask = ask
        self.hide = hide
        self.minimize = minimize
        self.tray_ready = tray_ready
        self.exiting = False

    def closing(self):
        if self.exiting:
            return True
        answer = self.ask()
        if answer == YES:
            self.exiting = True
            return True
        if answer == NO:
            if self.tray_ready():
                self.hide()
            else:
                self.minimize()
        return False
