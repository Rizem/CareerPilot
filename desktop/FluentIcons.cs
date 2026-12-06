using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Shapes;

namespace CareerPilot.Desktop;

// Consistent 24px outline system; the stroke, cap and join are shared by all screens.
internal static class FluentIcons
{
    private static readonly Dictionary<string, string> Shapes = new()
    {
        ["overview"] = "M3,10 L12,2.5 21,10 V21 H15 V14 H9 V21 H3 Z",
        ["agent"] = "M13.5,2 L4.5,13 H11 L10,22 20,10 H13 Z",
        ["vacancies"] = "M3,7 H21 Q22,7 22,9 V20 Q22,21 20,21 H4 Q2,21 2,19 V9 Q2,7 3,7 Z M8,7 V4 Q8,3 10,3 H14 Q16,3 16,4 V7 M2,12 H10 M14,12 H22 M10,11 H14 V14 H10 Z",
        ["profiles"] = "M12,3 L22,8.5 12,14 2,8.5 Z M2,13 L12,18.5 22,13 M2,17.5 L12,23 22,17.5",
        ["facts"] = "M12,5 C9,2 5,2 2.5,4 V20 C5,18 9,18 12,21 C15,18 19,18 21.5,20 V4 C19,2 15,2 12,5 V21",
        ["resumes"] = "M4,2 H15 L20,7 V22 H4 Z M15,2 V7 H20 M8,17 H16 M8,19 H14 M12,9 A2,2 0 1 1 12,13 A2,2 0 1 1 12,9 M8,15 Q12,12 16,15",
        ["applications"] = "M2,3 L22,12 2,21 5,13 16,12 5,11 Z",
        ["inbox"] = "M3,5 H21 Q22,5 22,7 V18 Q22,20 20,20 H4 Q2,20 2,18 V7 Q2,5 3,5 Z M3,7 L12,14 21,7",
        ["analytics"] = "M4,21 V15 M9,21 V11 M14,21 V7 M19,21 V3",
        ["jobs"] = "M5,7 H19 Q21,7 21,9 V19 Q21,21 19,21 H5 Q3,21 3,19 V9 Q3,7 5,7 Z M12,7 V3 M10.7,3 A1.3,1.3 0 1 1 13.3,3 A1.3,1.3 0 1 1 10.7,3 M1,12 V16 M23,12 V16 M8,12 V13 M16,12 V13 M9,17 H15",
        ["settings"] = "M9,2 H15 L15.8,5.4 18,6.7 21.2,5.8 23,9 20.6,11.3 V12.7 L23,15 21.2,18.2 18,17.3 15.8,18.6 15,22 H9 L8.2,18.6 6,17.3 2.8,18.2 1,15 3.4,12.7 V11.3 L1,9 2.8,5.8 6,6.7 8.2,5.4 Z M12,8.5 A3.5,3.5 0 1 1 12,15.5 A3.5,3.5 0 1 1 12,8.5",
        ["audit"] = "M3,5 H21 V22 H3 Z M7,2 V8 M17,2 V8 M3,10 H21 M7,14 H8 M12,14 H13 M17,14 H18 M7,18 H8 M12,18 H13 M17,18 H18",
        ["question"] = "M4,19 L2,22 3,15 A10,10 0 1 1 7,20 Z M9,8 C9,4 16,4 16,8 C16,11 12,11 12,14 M12,17 H12.01",
        ["file"] = "M5,2 H14 L20,8 V22 H5 Z M14,2 V8 H20",
        ["target"] = "M12,2 A10,10 0 1 1 12,22 A10,10 0 1 1 12,2 M12,6 A6,6 0 1 1 12,18 A6,6 0 1 1 12,6 M12,10 A2,2 0 1 1 12,14 A2,2 0 1 1 12,10",
        ["clock"] = "M12,2 A10,10 0 1 1 12,22 A10,10 0 1 1 12,2 M12,6 V12 L16,15",
        ["chevron"] = "M9,5 L16,12 9,19",
        ["arrow"] = "M3,12 H20 M14,6 L20,12 14,18",
        ["pause"] = "M9,5 V19 M15,5 V19",
        ["tune"] = "M3,6 H8 M12,6 H21 M10,3 V9 M3,12 H14 M18,12 H21 M16,9 V15 M3,18 H6 M10,18 H21 M8,15 V21",
        ["glass"] = "M3,3 H16 V16 H3 Z M8,8 H21 V21 H8 Z",
        ["sun"] = "M12,2 V4 M12,20 V22 M2,12 H4 M20,12 H22 M5,5 L7,7 M17,17 L19,19 M5,19 L7,17 M17,7 L19,5 M12,7 A5,5 0 1 1 12,17 A5,5 0 1 1 12,7",
        ["play"] = "M7,4 L20,12 7,20 Z",
        ["refresh"] = "M20,9 A8,8 0 0 0 5,7 L3,10 M3,4 V10 H9 M4,15 A8,8 0 0 0 19,17 L21,14 M21,20 V14 H15",
        ["monitor"] = "M2,3 H22 V17 H2 Z M12,17 V21 M7,21 H17",
        ["info"] = "M12,2 A10,10 0 1 1 12,22 A10,10 0 1 1 12,2 M12,11 V17 M12,7 H12.01",
        ["warning"] = "M12,2 A10,10 0 1 1 12,22 A10,10 0 1 1 12,2 M12,6 V13 M12,17 H12.01",
        ["done"] = "M12,2 A10,10 0 1 1 12,22 A10,10 0 1 1 12,2 M7,12 L10.5,15.5 17,9",
        ["opportunity"] = "M9,2 L11.5,8.5 18,11 11.5,13.5 9,20 6.5,13.5 0,11 6.5,8.5 Z M19,3 L20.1,6 23,7 20.1,8 19,11 17.9,8 15,7 17.9,6 Z"
    };

    internal static FrameworkElement Create(string name, double size = 22, Brush? color = null)
    {
        var canvas = new Canvas { Width = 24, Height = 24 };
        var path = new Path { Data = Geometry.Parse(Shapes[name]), Stroke = color ?? (Brush)Application.Current.FindResource("Ink"), StrokeThickness = 1.65, StrokeStartLineCap = PenLineCap.Round, StrokeEndLineCap = PenLineCap.Round, StrokeLineJoin = PenLineJoin.Round };
        canvas.Children.Add(path);
        return new Viewbox { Width = size, Height = size, Child = canvas, Stretch = Stretch.Uniform, VerticalAlignment = VerticalAlignment.Center, HorizontalAlignment = HorizontalAlignment.Center, IsHitTestVisible = false };
    }
}
