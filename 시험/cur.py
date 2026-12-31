import ctypes
import sys
import time
sys.path.insert(0, "app")
import movie
U = ctypes.WinDLL("user32")
print("마우스 있음", U.GetSystemMetrics(19), "단추", U.GetSystemMetrics(43))
s = movie.Screen((200, 200, 200, 120))


def look(name):
    i = movie._CursorInfo(ctypes.sizeof(movie._CursorInfo))
    s._cursor_info(ctypes.byref(i))
    s.cursor = False
    s.grab()
    a = ctypes.string_at(s.bits, s.bytes)
    s.cursor = True
    s.grab()
    b = ctypes.string_at(s.bits, s.bytes)
    print(name, "flags", i.flags, "cursor", i.cursor, i.at.x, i.at.y,
          "바뀐 칸", sum(a[n:n + 3] != b[n:n + 3] for n in range(0, len(a), 4)))


U.SetCursorPos(300, 250)
time.sleep(.5)
look("그냥")
for n in range(5):
    U.mouse_event(1, 1, 1, 0, 0)
    time.sleep(.1)
look("움직인 뒤")
i = movie._CursorInfo(ctypes.sizeof(movie._CursorInfo))
real = s._cursor_info


def pretend(p):
    done = real(p)
    p._obj.flags = 1
    p._obj.cursor = p._obj.cursor or U.LoadCursorW(None, 32512)
    return done


s._cursor_info = pretend
look("보인다고 치면")
