from rich.text import Text
from textual import on, work
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Center, Horizontal, Vertical
from textual.screen import Screen
from textual.widgets import Button, Input, Static

from ..fmt import DOWN, GOLD, MUTED, UP
from ..session import SignInError, SignInSettings, SiteSession, clean_code, format_code

MARK = [
    "  ╻        ▁▄▀",
    " ▐█▌    ▁▄▀   ",
    "▄▟█▙▄▄▀▀      ",
    " ▐█▌          ",
    "  ╰──         ",
]


class LoginScreen(Screen[bool]):
    BINDINGS = [
        Binding("ctrl+e", "email_code", "Email me a code"),
        Binding("ctrl+q", "quit", "Quit"),
    ]

    DEFAULT_CSS = """
    LoginScreen { align: center middle; background: #000000; }
    #login-card { width: 64; height: auto; padding: 1 3; border: round #2b2b2b; background: #0c0c0c; }
    #login-mark { height: 5; color: #ffa028; }
    #login-brand { height: 1; color: $foreground; text-style: bold; }
    #login-site { height: 1; color: $text-muted; margin-bottom: 1; }
    #login-help { height: auto; color: $secondary; margin-bottom: 1; }
    .login-label { height: 1; color: $text-muted; }
    #login-code, #login-otp { margin-bottom: 1; background: #000000; border: tall #2b2b2b; color: $foreground; }
    #login-code:focus, #login-otp:focus { border: tall #ffa028; }
    #login-buttons { height: 3; }
    #login-buttons Button { height: 3; border: tall #2b2b2b; text-style: bold; }
    #login-submit { background: #ffa028; color: #000000; border: tall #ffa028; margin-right: 2; min-width: 14; }
    #login-submit:hover { background: #ffb84d; }
    #login-email { background: #0c0c0c; color: $foreground; min-width: 22; }
    #login-email:hover { border: tall #ffa028; }
    #login-status { height: auto; margin-top: 1; }
    #login-foot { height: auto; color: #4a4a4a; margin-top: 1; }
    """

    def __init__(self, session: SiteSession):
        super().__init__()
        self.session = session
        self.settings = SignInSettings()
        self.busy = False

    def compose(self) -> ComposeResult:
        with Center():
            with Vertical(id="login-card"):
                yield Static("\n".join(MARK), id="login-mark")
                yield Static("tiberius", id="login-brand")
                yield Static(f"Signing in to {self.session.site.removeprefix('https://')}", id="login-site")
                yield Static("Enter the access code from the latest tiberius email. A new code arrives every 30 minutes.", id="login-help")
                yield Static("Access code", classes="login-label")
                yield Input(placeholder="XXXX-XXXX-XXXX", id="login-code")
                yield Static("Authenticator code", classes="login-label", id="login-otp-label")
                yield Input(placeholder="6 digits", id="login-otp", max_length=6)
                with Horizontal(id="login-buttons"):
                    yield Button("Sign in", id="login-submit")
                    yield Button("Email me a code", id="login-email")
                yield Static("", id="login-status")
                yield Static("Every sign-in sends an alert email. tiberius never emails sign-in links.  Ctrl+E email a code · Ctrl+Q quit", id="login-foot")

    def on_mount(self) -> None:
        self.query_one("#login-otp-label").display = False
        self.query_one("#login-otp").display = False
        self.query_one("#login-code", Input).focus()
        self.load_settings()

    @work(exclusive=True, group="settings")
    async def load_settings(self) -> None:
        try:
            self.settings = await self.session.settings()
        except SignInError as exc:
            self.status(str(exc), DOWN)
            return
        self.query_one("#login-help", Static).update(
            f"Enter the access code from the latest tiberius email to {self.settings.inbox}. A new code arrives every 30 minutes.")
        show = self.settings.totp
        self.query_one("#login-otp-label").display = show
        self.query_one("#login-otp").display = show
        if not self.settings.email_ready:
            self.status("Code email isn't set up on the site yet.", GOLD)

    def status(self, message: str, color: str = MUTED) -> None:
        self.query_one("#login-status", Static).update(Text(message, style=color))

    @on(Input.Changed, "#login-code")
    def _format(self, event: Input.Changed) -> None:
        formatted = format_code(event.value)
        if formatted != event.value:
            event.input.value = formatted
            event.input.cursor_position = len(formatted)

    @on(Input.Changed, "#login-otp")
    def _digits(self, event: Input.Changed) -> None:
        digits = "".join(ch for ch in event.value if ch.isdigit())[:6]
        if digits != event.value:
            event.input.value = digits

    @on(Input.Submitted)
    def _submitted(self, event: Input.Submitted) -> None:
        if event.input.id == "login-code" and self.settings.totp and len(self.query_one("#login-otp", Input).value) < 6:
            self.query_one("#login-otp", Input).focus()
            return
        self.sign_in()

    @on(Button.Pressed, "#login-submit")
    def _submit_button(self) -> None:
        self.sign_in()

    @on(Button.Pressed, "#login-email")
    def _email_button(self) -> None:
        self.action_email_code()

    def action_email_code(self) -> None:
        self.request_code()

    @work(exclusive=True, group="request")
    async def request_code(self) -> None:
        self.status("Sending a code…", GOLD)
        try:
            message = await self.session.request_code()
        except SignInError as exc:
            self.status(str(exc), DOWN)
            return
        self.status(message, UP)
        self.query_one("#login-code", Input).focus()

    @work(exclusive=True, group="signin")
    async def sign_in(self) -> None:
        if self.busy:
            return
        code = clean_code(self.query_one("#login-code", Input).value)
        otp = self.query_one("#login-otp", Input).value
        if len(code) != 12:
            self.status("The access code has 12 letters and numbers.", GOLD)
            return
        if self.settings.totp and len(otp) != 6:
            self.status("Enter the 6-digit code from your authenticator app too.", GOLD)
            return
        self.busy = True
        self.status("Signing in…", GOLD)
        try:
            await self.session.sign_in(code, otp, self.settings.session_hours)
        except SignInError as exc:
            self.status(str(exc), DOWN)
            self.query_one("#login-otp", Input).value = ""
            return
        finally:
            self.busy = False
        self.status("Signed in.", UP)
        self.dismiss(True)

    def action_quit(self) -> None:
        self.app.exit()

