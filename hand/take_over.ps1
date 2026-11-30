# Brings the Jarvis browser window to the front (used by hand_server.py when you say "look alive, daddy's home").
# It only touches a Chrome or Edge window whose title starts with "Jarvis". Nothing else is focused or typed into.
# -Fullscreen also presses F11, but only once that Jarvis window really is in front.
# -FindOnly only says whether the window is there (for testing): it doesn't touch it.
param([switch]$Fullscreen, [switch]$FindOnly)

Add-Type @"
using System;
using System.Text;
using System.Runtime.InteropServices;
public static class JarvisWindow {
  delegate bool EnumProc(IntPtr h, IntPtr p);
  [DllImport("user32.dll")] static extern bool EnumWindows(EnumProc f, IntPtr p);
  [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
  [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetWindowText(IntPtr h, StringBuilder s, int n);
  [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetClassName(IntPtr h, StringBuilder s, int n);
  [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr h);
  [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int cmd);
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
  [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
  [DllImport("user32.dll")] public static extern void keybd_event(byte vk, byte scan, uint flags, UIntPtr extra);
  [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h, IntPtr pid);
  [DllImport("user32.dll")] static extern bool AttachThreadInput(uint a, uint b, bool attach);
  [DllImport("user32.dll")] static extern bool BringWindowToTop(IntPtr h);
  [DllImport("kernel32.dll")] static extern uint GetCurrentThreadId();
  // Windows doesn't let a background program take the front, unless it briefly joins the front window's input.
  public static void Front(IntPtr h) {
    uint me = GetCurrentThreadId(), front = GetWindowThreadProcessId(GetForegroundWindow(), IntPtr.Zero);
    bool joined = front != 0 && front != me && AttachThreadInput(me, front, true);
    BringWindowToTop(h); SetForegroundWindow(h);
    if (joined) AttachThreadInput(me, front, false);
  }
  public static IntPtr Find() {
    IntPtr found = IntPtr.Zero;
    EnumWindows((h, p) => {
      if (!IsWindowVisible(h)) return true;
      var t = new StringBuilder(512); GetWindowText(h, t, 512);
      var c = new StringBuilder(256); GetClassName(h, c, 256);
      if (c.ToString() == "Chrome_WidgetWin_1" && t.ToString().StartsWith("Jarvis") &&
          (t.ToString().EndsWith("Google Chrome") || t.ToString().EndsWith("Microsoft Edge"))) { found = h; return false; }
      return true;
    }, IntPtr.Zero);
    return found;
  }
}
"@

$h = [JarvisWindow]::Find()
if ($h -eq [IntPtr]::Zero) { Write-Output "not found"; exit 0 }
if ($FindOnly) { Write-Output ("found" + $(if ([JarvisWindow]::IsIconic($h)) { ", minimized" } else { "" })); exit 0 }
if ([JarvisWindow]::IsIconic($h)) { [void][JarvisWindow]::ShowWindow($h, 9) }   # 9 = restore if minimized
[JarvisWindow]::Front($h)
Start-Sleep -Milliseconds 250
if ([JarvisWindow]::GetForegroundWindow() -ne $h) {   # second try: minimize and restore, which Windows lets come forward
  [void][JarvisWindow]::ShowWindow($h, 6); [void][JarvisWindow]::ShowWindow($h, 9); [JarvisWindow]::Front($h)
  Start-Sleep -Milliseconds 300
}
if ([JarvisWindow]::GetForegroundWindow() -ne $h) { Write-Output "found, but Windows kept it behind"; exit 0 }
if ($Fullscreen) {
  [JarvisWindow]::keybd_event(0x7A, 0, 0, [UIntPtr]::Zero); [JarvisWindow]::keybd_event(0x7A, 0, 2, [UIntPtr]::Zero)   # F11
  Write-Output "in front, fullscreen"
} else { Write-Output "in front" }
