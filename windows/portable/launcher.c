#define UNICODE
#define _UNICODE
#include <windows.h>
#include <wchar.h>

int WINAPI wWinMain(HINSTANCE instance, HINSTANCE previous, PWSTR args, int show) {
    wchar_t dir[32768], python[32768];
    DWORD n = GetModuleFileNameW(NULL, dir, ARRAYSIZE(dir));
    if (!n || n >= ARRAYSIZE(dir) - 40) goto failure;
    wchar_t *sep = wcsrchr(dir, L'\\');
    if (!sep) goto failure;
    wcscpy(sep, L"\\runtime");
    wcscpy(python, dir);
    wcscat(python, L"\\pythonw.exe");
    int test = wcscmp(args, L"--self-test") == 0;
    wchar_t command[96] = L"pythonw.exe -I -B -X utf8 start.py";
    if (test) wcscat(command, L" --self-test");
    STARTUPINFOW si = { .cb = sizeof(si) };
    PROCESS_INFORMATION pi = {0};
    if (!CreateProcessW(python, command, NULL, NULL, FALSE, 0, NULL, dir, &si, &pi))
        goto failure;
    CloseHandle(pi.hThread);
    WaitForSingleObject(pi.hProcess, INFINITE);
    DWORD code = 1;
    GetExitCodeProcess(pi.hProcess, &code);
    CloseHandle(pi.hProcess);
    if (test || !code || code == 22) return (int)code;
failure:
    MessageBoxW(NULL,L"启动失败。请完整解压 ZIP，保留 runtime、scripts 和 models 目录。请使用 Windows 10/11 x64。",L"Iris Check",MB_OK|MB_ICONERROR);
    return 1;
}
