"""OpenAI credentials for this Windows user. The web interface never handles a secret."""
import ctypes as ct
from ctypes import wintypes as win
from getpass import getpass
import os
import re
import sys

TARGET = 'AtlasMRI/OpenAI'
GENERIC = 1
LOCAL_MACHINE = 2  # Current user, persists across logons on this machine only.
NOT_FOUND = 1168


class Credential(ct.Structure):
    _fields_ = [
        ('flags', win.DWORD), ('kind', win.DWORD), ('target', win.LPWSTR),
        ('comment', win.LPWSTR), ('last_written', win.FILETIME),
        ('size', win.DWORD), ('blob', ct.c_void_p), ('persist', win.DWORD),
        ('count', win.DWORD), ('attributes', ct.c_void_p), ('alias', win.LPWSTR),
        ('user', win.LPWSTR),
    ]


def _vault():
    dll = ct.WinDLL('advapi32', use_last_error=True)
    ptr = ct.POINTER(Credential)
    dll.CredReadW.argtypes = (win.LPCWSTR, win.DWORD, win.DWORD, ct.POINTER(ptr))
    dll.CredWriteW.argtypes = (ptr, win.DWORD)
    dll.CredDeleteW.argtypes = (win.LPCWSTR, win.DWORD, win.DWORD)
    dll.CredFree.argtypes = (ct.c_void_p,)
    dll.CredFree.restype = None
    return dll


def _read():
    if sys.platform != 'win32':
        return ''
    vault = _vault()
    ptr = ct.POINTER(Credential)()
    if not vault.CredReadW(TARGET, GENERIC, 0, ct.byref(ptr)):
        if ct.get_last_error() == NOT_FOUND:
            return ''
        raise ct.WinError(ct.get_last_error())
    try:
        entry = ptr.contents
        return ct.string_at(entry.blob, entry.size).decode('utf-16-le')
    finally:
        vault.CredFree(ptr)


def valid_key(value):
    return re.fullmatch(r'sk-[A-Za-z0-9_-]{16,510}', value) is not None


def _save(value):
    if not valid_key(value):
        raise ValueError('密钥格式不正确，请复制完整的 OpenAI API Key。')
    blob = ct.create_string_buffer(value.encode('utf-16-le'))
    try:
        entry = Credential(kind=GENERIC, target=TARGET, user='OpenAI',
                           size=ct.sizeof(blob)-1, blob=ct.addressof(blob), persist=LOCAL_MACHINE)
        if not _vault().CredWriteW(ct.byref(entry), 0):
            raise ct.WinError(ct.get_last_error())
    finally:
        ct.memset(blob, 0, ct.sizeof(blob))


def get_key():
    """Called only for an explicit API action, never on local-mode startup."""
    value = os.environ.get('OPENAI_API_KEY', '').strip()
    if value:
        return value, 'env'
    try:
        value = _read().strip()
    except (OSError, UnicodeError):
        raise ValueError('无法读取 Windows 凭据，请检查系统设置或使用 OPENAI_API_KEY 环境变量。') from None
    return value, 'windows' if value else 'none'


def configure():
    # Never let getpass fall back to an echoed or redirected input stream.
    if sys.platform != 'win32' or not sys.stdin.isatty() or sys.stdin is not sys.__stdin__:
        print('请在 Windows 交互窗口运行，或在启动前设置 OPENAI_API_KEY。')
        return 1
    print('Atlas MRI   |   OpenAI API\n')
    print('仅保存在当前用户的 Windows 凭据管理器中。此步骤不会联网。')
    if os.environ.get('OPENAI_API_KEY', '').strip():
        print('当前优先使用环境变量 OPENAI_API_KEY。请修改该变量并重新启动扫描助手。')
        return 1
    if _read():
        choice = input('\n已保存密钥。按 1 更换，按 2 移除，直接回车取消。 ').strip()
        if choice == '2':
            if input('只移除本机 Atlas MRI 凭据？输入 YES 确认。 ').strip() != 'YES':
                return 0
            if not _vault().CredDeleteW(TARGET, GENERIC, 0):
                raise ct.WinError(ct.get_last_error())
            print('已移除本机凭据。')
            return 0
        if choice != '1':
            return 0
    print('\n粘贴 API Key 后按回车。输入不会显示，留空取消。')
    value = getpass('OpenAI API Key > ').strip()
    if value:
        _save(value)
        print('已保存。请回到扫描助手，在 OpenAI 设置中测试连接。')
    return 0


if __name__ == '__main__':
    try:
        code = configure()
    except (KeyboardInterrupt, EOFError):
        code = 0
    except (OSError, UnicodeError):
        print('无法访问 Windows 凭据管理器。请检查系统设置，或使用环境变量 OPENAI_API_KEY。')
        code = 1
    except ValueError as err:
        print(err)
        code = 1
    if sys.stdin.isatty():
        try:
            input('\n按回车关闭此窗口。')
        except (EOFError, KeyboardInterrupt):
            pass
    raise SystemExit(code)
