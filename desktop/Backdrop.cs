using System.Runtime.InteropServices;
using System.Windows;
using System.Windows.Interop;
using System.Windows.Media;

namespace CareerPilot.Desktop;

internal static class Backdrop
{
    [StructLayout(LayoutKind.Sequential)] private struct Margins { public int Left, Right, Top, Bottom; }
    [DllImport("dwmapi.dll")] private static extern int DwmSetWindowAttribute(IntPtr hwnd, int attribute, ref int value, int size);
    [DllImport("dwmapi.dll")] private static extern int DwmExtendFrameIntoClientArea(IntPtr hwnd, ref Margins margins);
    public static void Clear(Window window)
    {
        var hwnd = new WindowInteropHelper(window).Handle;
        if (hwnd == IntPtr.Zero) return;
        if (OperatingSystem.IsWindowsVersionAtLeast(10, 0, 22621))
        {
            var none = 1;
            _ = DwmSetWindowAttribute(hwnd, 38, ref none, sizeof(int));
            var margins = new Margins();
            _ = DwmExtendFrameIntoClientArea(hwnd, ref margins);
        }
        if (HwndSource.FromHwnd(hwnd)?.CompositionTarget is { } target) target.BackgroundColor = Color.FromRgb(17,26,39);
    }
    public static bool Apply(Window window, bool acrylic = false)
    {
        if (!OperatingSystem.IsWindowsVersionAtLeast(10, 0, 22621) || SystemParameters.HighContrast) return false;
        var hwnd = new WindowInteropHelper(window).Handle;
        if (hwnd == IntPtr.Zero) return false;
        var dark = 1; var corners = 2; var material = acrylic ? 3 : 2;
        _ = DwmSetWindowAttribute(hwnd, 20, ref dark, sizeof(int));
        _ = DwmSetWindowAttribute(hwnd, 33, ref corners, sizeof(int));
        var r = DwmSetWindowAttribute(hwnd, 38, ref material, sizeof(int));
        if (r != 0) return false;
        var margins = new Margins { Left = -1, Right = -1, Top = -1, Bottom = -1 };
        if (DwmExtendFrameIntoClientArea(hwnd, ref margins) != 0) return false;
        if (HwndSource.FromHwnd(hwnd)?.CompositionTarget is { } target) target.BackgroundColor = Colors.Transparent;
        window.Background = Brushes.Transparent;
        return true;
    }
}
