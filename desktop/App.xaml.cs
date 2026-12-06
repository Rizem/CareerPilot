using System.Windows;

namespace CareerPilot.Desktop;
public partial class App : Application
{
    protected override void OnStartup(StartupEventArgs e)
    {
        base.OnStartup(e);
        HoverMotion.Install();
        if (e.Args.Length == 2 && e.Args[0] == "--build-icon")
        {
            try { IconWriter.Write((System.Windows.Media.ImageSource)FindResource("CareerPilotBrand"), e.Args[1]); Shutdown(0); }
            catch { Shutdown(1); }
            return;
        }
        if (e.Args.Contains("--self-test", StringComparer.Ordinal) || (e.Args.Length == 2 && (e.Args[0] == "--preview" || e.Args[0] == "--analytics-preview")))
        {
            // Validate bundled resources, root discovery and native window construction without showing
            // a window, connecting to the server, touching the database or launching the backend.
            try
            {
                _ = LocalApi.FindRoot(AppContext.BaseDirectory);
                var window = new MainWindow();
                if (window.Content == null || window.FindName("Navigation") == null || window.FindName("Page") == null) throw new InvalidOperationException("Interface resources missing");
                DesktopVisualTest.Validate(window, e.Args.Length == 2 && e.Args[0] == "--preview" ? e.Args[1] : null);
                DesktopVisualTest.ValidateAnalytics(window,e.Args.Length==2&&e.Args[0]=="--analytics-preview"?e.Args[1]:null);
                Shutdown(0);
            }
            catch { Shutdown(1); }
            return;
        }
        MainWindow = new MainWindow();
        MainWindow.Show();
    }
}
