import platform
import shutil
import subprocess
import sys


def command_version(command: list[str]) -> str:
    executable = shutil.which(command[0])
    if not executable:
        return "NOT FOUND"
    try:
        result = subprocess.run(command, capture_output=True, text=True, check=False)
        text = (result.stdout or result.stderr).strip().splitlines()
        return text[0] if text else "FOUND"
    except Exception as exc:
        return f"ERROR: {exc}"


print(f"OS: {platform.platform()}")
print(f"Python: {sys.version.split()[0]}")
print(f"Git: {command_version(['git', '--version'])}")
print(f"Docker: {command_version(['docker', '--version'])}")

if sys.version_info < (3, 11):
    raise SystemExit("ERROR: Python 3.11+ is required by the thesis plan.")

print("ENVIRONMENT_VERSION_CHECK_OK")
