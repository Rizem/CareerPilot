using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Media.Animation;

namespace CareerPilot.Desktop;

internal static class HoverMotion
{
    private static bool installed;
    internal static void Install()
    {
        if(installed)return;installed=true;
        EventManager.RegisterClassHandler(typeof(Button),UIElement.MouseEnterEvent,new MouseEventHandler((s,_)=>{if(s is Button b&&b.IsEnabled)Move(b,-1.5);}));
        EventManager.RegisterClassHandler(typeof(Button),UIElement.MouseLeaveEvent,new MouseEventHandler((s,_)=>{if(s is Button b)Move(b,0);}));
    }
    internal static void AttachCard(Border card)
    {
        card.MouseEnter+=(_,_)=>Move(card,-1.5);
        card.MouseLeave+=(_,_)=>Move(card,0);
    }
    private static void Move(FrameworkElement element,double y)
    {
        if(!SystemParameters.ClientAreaAnimation||SystemParameters.HighContrast)return;
        if(element.RenderTransform is not TranslateTransform transform||transform.IsFrozen)
        {
            if(!element.RenderTransform.Value.IsIdentity)return;
            transform=new TranslateTransform();element.RenderTransform=transform;
        }
        transform.BeginAnimation(TranslateTransform.YProperty,new DoubleAnimation(y,TimeSpan.FromMilliseconds(145))
        {EasingFunction=new QuadraticEase{EasingMode=EasingMode.EaseOut}},HandoffBehavior.SnapshotAndReplace);
    }
}
