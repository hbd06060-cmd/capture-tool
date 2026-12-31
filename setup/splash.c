/* 설치 파일을 푸는 동안 뜨는 카드. 그림은 splash_image.py 가 만든다.
   Local\CaptureToolSetupReady 신호가 오면 사라진다. */
#ifndef UNICODE
#define UNICODE
#endif
#ifndef _UNICODE
#define _UNICODE
#endif
#include <windows.h>

typedef struct { UINT32 v; void *cb; BOOL a, b; } GpInput;
typedef struct { float x, y, w, h; } RectF_;
int WINAPI GdiplusStartup(ULONG_PTR *, const GpInput *, void *);
int WINAPI GdipCreateBitmapFromFile(const WCHAR *, void **);
int WINAPI GdipGetImageWidth(void *, UINT *);
int WINAPI GdipGetImageHeight(void *, UINT *);
int WINAPI GdipCreateBitmapFromScan0(int, int, int, int, BYTE *, void **);
int WINAPI GdipGetImageGraphicsContext(void *, void **);
int WINAPI GdipSetInterpolationMode(void *, int);
int WINAPI GdipSetPixelOffsetMode(void *, int);
int WINAPI GdipSetSmoothingMode(void *, int);
int WINAPI GdipDrawImageRectI(void *, void *, int, int, int, int);
int WINAPI GdipCreateSolidFill(DWORD, void **);
int WINAPI GdipCreatePath(int, void **);
int WINAPI GdipDeletePath(void *);
int WINAPI GdipAddPathArc(void *, float, float, float, float, float, float);
int WINAPI GdipClosePathFigure(void *);
int WINAPI GdipFillPath(void *, void *, void *);
int WINAPI GdipFlush(void *, int);

#ifndef BAR_X
#error "build.py 가 막대 자리를 알려 준다"
#endif

static double dpi_scale(HMONITOR monitor)
{
    typedef HRESULT (WINAPI *Fn)(HMONITOR, int, UINT *, UINT *);
    UINT x = 96, y = 96;
    HMODULE lib = LoadLibraryW(L"shcore.dll");
    Fn fn = lib ? (Fn)(void *)GetProcAddress(lib, "GetDpiForMonitor") : NULL;
    if (!fn || fn(monitor, 0, &x, &y) != S_OK || !x) {
        HDC dc = GetDC(NULL);
        x = GetDeviceCaps(dc, LOGPIXELSX);
        ReleaseDC(NULL, dc);
    }
    return x / 96.0;
}

int WINAPI wWinMain(HINSTANCE self, HINSTANCE prev, PWSTR line, int show)
{
    WCHAR path[MAX_PATH * 2];
    WNDCLASSW type = {0};
    GpInput input = {1, NULL, FALSE, FALSE};
    ULONG_PTR token;
    void *picture = NULL, *canvas = NULL, *g = NULL, *white = NULL;
    UINT pw = 0, ph = 0;
    int w, h, n, step = 0;
    BYTE *bits = NULL, *clean;
    HANDLE ready = CreateEventW(NULL, TRUE, FALSE,
                                L"Local\\CaptureToolSetupReady");
    DWORD born = GetTickCount();
    MONITORINFO info = {sizeof info};
    HMONITOR monitor;
    POINT mouse = {0, 0}, zero = {0, 0}, at;
    double s;
    (void)prev; (void)line; (void)show;

    {   /* 배율이 다른 모니터에서도 흐려지지 않게 */
        typedef BOOL (WINAPI *Fn)(HANDLE);
        Fn fn = (Fn)(void *)GetProcAddress(GetModuleHandleW(L"user32.dll"),
                                           "SetProcessDpiAwarenessContext");
        if (!fn || !fn((HANDLE)-4)) SetProcessDPIAware();
    }
    n = GetModuleFileNameW(NULL, path, MAX_PATH * 2 - 16);
    while (n > 0 && path[n - 1] != L'\\') n--;
    lstrcpyW(path + n, L"splash.png");
    if (GdiplusStartup(&token, &input, NULL) ||
        GdipCreateBitmapFromFile(path, &picture)) return 1;
    GdipGetImageWidth(picture, &pw);
    GdipGetImageHeight(picture, &ph);

    GetCursorPos(&mouse);
    monitor = MonitorFromPoint(mouse, MONITOR_DEFAULTTOPRIMARY);
    GetMonitorInfoW(monitor, &info);
    s = dpi_scale(monitor);
    w = (int)(pw / 2.0 * s + .5);
    h = (int)(ph / 2.0 * s + .5);
    at.x = (info.rcWork.left + info.rcWork.right - w) / 2;
    at.y = (info.rcWork.top + info.rcWork.bottom - h) / 2;

    HDC screen = GetDC(NULL), memory = CreateCompatibleDC(screen);
    BITMAPINFO bi = {0};
    bi.bmiHeader.biSize = sizeof bi.bmiHeader;
    bi.bmiHeader.biWidth = w;
    bi.bmiHeader.biHeight = -h;
    bi.bmiHeader.biPlanes = 1;
    bi.bmiHeader.biBitCount = 32;
    HBITMAP sheet = CreateDIBSection(screen, &bi, DIB_RGB_COLORS,
                                     (void **)&bits, NULL, 0);
    if (!sheet) return 1;
    SelectObject(memory, sheet);
    /* 0xE200B = 미리 곱한 32비트 */
    if (GdipCreateBitmapFromScan0(w, h, w * 4, 0xE200B, bits, &canvas) ||
        GdipGetImageGraphicsContext(canvas, &g)) return 1;
    GdipSetInterpolationMode(g, 7);
    GdipSetPixelOffsetMode(g, 4);
    GdipSetSmoothingMode(g, 4);
    GdipDrawImageRectI(g, picture, 0, 0, w, h);
    GdipFlush(g, 1);
    GdipCreateSolidFill(0xFFFFFFFF, &white);
    clean = (BYTE *)HeapAlloc(GetProcessHeap(), 0, (SIZE_T)w * h * 4);
    if (!clean) return 1;
    CopyMemory(clean, bits, (SIZE_T)w * h * 4);

    type.lpfnWndProc = DefWindowProcW;
    type.hInstance = self;
    type.lpszClassName = L"CaptureToolSplash";
    type.hCursor = LoadCursorW(NULL, (LPCWSTR)IDC_APPSTARTING);
    RegisterClassW(&type);
    HWND window = CreateWindowExW(WS_EX_LAYERED | WS_EX_TOOLWINDOW,
                                  type.lpszClassName, L"캡처도구 설치",
                                  WS_POPUP, at.x, at.y, w, h,
                                  NULL, NULL, self, NULL);
    if (!window) return 1;

    for (;;) {
        MSG message;
        SIZE size = {w, h};
        BLENDFUNCTION blend = {AC_SRC_OVER, 0, 255, AC_SRC_ALPHA};
        DWORD age = GetTickCount() - born;
        float bx = BAR_X * s, by = BAR_Y * s, bw = BAR_W * s, bh = BAR_H * s;
        float piece = bw * .3f;
        float left = (bw + piece) * (step % 90) / 90.f - piece;
        float right = left + piece;
        if (left < 0) left = 0;
        if (right > bw) right = bw;

        CopyMemory(bits, clean, (SIZE_T)w * h * 4);
        if (right - left > bh) {
            void *path_ = NULL;
            GdipCreatePath(0, &path_);
            GdipAddPathArc(path_, bx + left, by, bh, bh, 90, 180);
            GdipAddPathArc(path_, bx + right - bh, by, bh, bh, 270, 180);
            GdipClosePathFigure(path_);
            GdipFillPath(g, white, path_);
            GdipFlush(g, 1);
            GdipDeletePath(path_);
        }
        if (age < 130) blend.SourceConstantAlpha = (BYTE)(age * 255 / 130);
        UpdateLayeredWindow(window, screen, &at, &size, memory, &zero, 0,
                            &blend, ULW_ALPHA);
        if (step++ == 0) {
            ShowWindow(window, SW_SHOW);
            SetForegroundWindow(window);
        }
        if (MsgWaitForMultipleObjects(1, &ready, FALSE, 16, QS_ALLINPUT) ==
                WAIT_OBJECT_0 || age > 300000) break;
        while (PeekMessageW(&message, NULL, 0, 0, PM_REMOVE))
            DispatchMessageW(&message);
    }
    DestroyWindow(window);
    return 0;
}
