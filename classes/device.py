import re
from classes.i18n import tr

from netmiko import ConnectHandler
try:
    from netmiko.exceptions import NetmikoAuthenticationException, NetmikoTimeoutException
except Exception:  # compatibility with older Netmiko layouts
    from netmiko import NetmikoAuthenticationException, NetmikoTimeoutException

from classes.reason_codes import SSH_AUTH_FAILED, DEVICE_UNREACHABLE


class Device:
    """Transport only. Vendor detection/parsing belongs to vendor drivers."""

    _CLI_PROMPT = r"(?m:^[ \t]*(?:[\w][\w.:/@()\[\]~+\-]*[>#]|<[^<>\s]+>|\[[^\[\]\s]+\])[ \t]*$)"

    def __init__(self, ip, username, password):
        self.ip = ip
        self.username = username
        self.password = password
        self.connection = None
        self._prompt = None
        self.last_error = ""
        self.last_reason_code = None

    def connect(self):
        try:
            self.connection = ConnectHandler(
                device_type="autodetect",
                host=self.ip,
                username=self.username,
                password=self.password,
                global_delay_factor=2,
                read_timeout_override=100,
                timeout=30,
                fast_cli=False,
            )
            try:
                self._prompt = self.find_prompt()
                self.connection.base_prompt = self._prompt
            except Exception as exc:
                raise NetmikoTimeoutException(tr("SSH подключён, CLI-приглашение не получено: {exc}").format(exc=exc)) from exc
            self.last_reason_code = None
            return True
        except NetmikoAuthenticationException as exc:
            self.last_error = str(exc)
            self.last_reason_code = SSH_AUTH_FAILED
        except NetmikoTimeoutException as exc:
            self.last_error = str(exc)
            self.last_reason_code = DEVICE_UNREACHABLE
        except Exception as exc:
            self.last_error = str(exc)
            self.last_reason_code = DEVICE_UNREACHABLE
        if self.connection is not None:
            try:
                self.disconnect()
            except Exception:
                pass  # Preserve the original connection or prompt error.
        print(tr("Не удалось подключиться к {ip}: {error}").format(ip=self.ip, error=self.last_error))
        return False

    def send_detection_command(self, command: str):
        """Vendor detection must preserve the original Netmiko behaviour.

        Do not route piped detection probes through send_command_timing(): on
        some platforms that returns the echoed command and can create false
        vendor matches (for example BCOM in the command text on Huawei).
        """
        if not self.connection:
            raise RuntimeError(tr("Нет активного подключения для выполнения команд."))
        return self._send_expecting_prompt(command)

    def send_command(self, command: str):
        """Normal data collection keeps the legacy pipe behaviour."""
        if not self.connection:
            raise RuntimeError(tr("Нет активного подключения для выполнения команд."))
        if "|" in command:
            return self.connection.send_command_timing(command)
        return self._send_expecting_prompt(command)

    def _send_expecting_prompt(self, command: str):
        prompt = self._prompt or self.find_prompt()
        return self.connection.send_command(
            command, expect_string=rf"(?m:^[ \t]*{re.escape(prompt)}[ \t]*$)",
        )

    def find_prompt(self):
        """Приглашение CLI (например, 'MC-LAG-SW-1#') — источник hostname для платформ без команды hostname."""
        if not self.connection:
            raise RuntimeError(tr("Нет активного подключения для выполнения команд."))
        prompt = self.connection.find_prompt(pattern=self._CLI_PROMPT).strip()
        if not re.fullmatch(self._CLI_PROMPT, prompt):
            raise ValueError(tr("Неподходящее CLI-приглашение: {prompt!r}").format(prompt=prompt))
        return prompt

    def disconnect(self):
        if self.connection:
            try:
                self.connection.disconnect()
            finally:
                self.connection = None
                self._prompt = None
