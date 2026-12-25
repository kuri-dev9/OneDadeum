// 온다듬.exe: 콘솔 창 없이 app 폴더의 Python으로 프로그램을 띄우고 바로 끝난다.
#define UNICODE
#define _UNICODE
#include <windows.h>
#include <wchar.h>

int WINAPI WinMain(HINSTANCE inst, HINSTANCE prev, LPSTR args, int show) {
    static wchar_t dir[32768], py[32768], cmd[32768];
    DWORD n = GetModuleFileNameW(NULL, dir, 32000);
    wchar_t *slash = n ? wcsrchr(dir, L'\\') : NULL;
    if (!slash) return 1;
    wcscpy(slash, L"\\app");
    _snwprintf(py, 32767, L"%ls\\python\\pythonw.exe", dir);
    _snwprintf(cmd, 32767, L"\"%ls\" \"%ls\\one_dadeum.py\"", py, dir);
    STARTUPINFOW si = { .cb = sizeof si };
    PROCESS_INFORMATION pi;
    if (!CreateProcessW(py, cmd, NULL, NULL, FALSE, 0, NULL, dir, &si, &pi)) {
        MessageBoxW(NULL, L"압축을 먼저 모두 푼 다음, 풀린 폴더 안의 온다듬.exe를 실행해 주세요.",
                    L"온다듬", MB_OK | MB_ICONINFORMATION);
        return 1;
    }
    AllowSetForegroundWindow(pi.dwProcessId);  // 브라우저가 앞에 뜨도록 허용한다
    CloseHandle(pi.hThread);
    CloseHandle(pi.hProcess);
    return 0;
}
