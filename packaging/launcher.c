/* 앱 실행 파일: 옆에 있는 파이썬 부품으로 app\boot.pyc 를 실행한다. */
#define PY_SSIZE_T_CLEAN
#include <Python.h>
#include <windows.h>
static void fail(const wchar_t *what){ MessageBoxW(NULL, what, APPNAME, MB_ICONERROR); }
int WINAPI wWinMain(HINSTANCE a, HINSTANCE b, PWSTR c, int d){
    wchar_t exe[1024], dir[1024], path[1200];
    GetModuleFileNameW(NULL, exe, 1024); wcscpy(dir, exe); *wcsrchr(dir, L'\\') = 0;
    PyPreConfig pre; PyPreConfig_InitIsolatedConfig(&pre); pre.utf8_mode = 1;
    PyStatus s = Py_PreInitialize(&pre);
    PyConfig k; PyConfig_InitIsolatedConfig(&k);
    k.site_import = 0; k.write_bytecode = 0; k.pathconfig_warnings = 0; k.buffered_stdio = 0;
    PyConfig_SetString(&k, &k.program_name, exe); PyConfig_SetString(&k, &k.executable, exe);
    PyConfig_SetString(&k, &k.home, dir); PyConfig_SetString(&k, &k.prefix, dir); PyConfig_SetString(&k, &k.exec_prefix, dir);
    k.module_search_paths_set = 1;
    const wchar_t *parts[] = {L"\\python312.zip", L"\\lib", L"\\app"};
    for (int i = 0; i < 3; i++){ wsprintfW(path, L"%s%s", dir, parts[i]); PyWideStringList_Append(&k.module_search_paths, path); }
    wchar_t *av[] = {exe}; PyConfig_SetArgv(&k, 1, av);
    PyConfig_SetString(&k, &k.run_module, L"boot");
    s = Py_InitializeFromConfig(&k); PyConfig_Clear(&k);
    if (PyStatus_Exception(s)){ fail(L"프로그램 파일이 손상됐습니다. 다시 설치해주세요."); return 1; }
    return Py_RunMain();
}
