using System.IO;
using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using Ellipse = System.Windows.Shapes.Ellipse;

namespace CareerPilot.Desktop;

internal static class DesktopVisualTest
{
    // Synthetic visual fixtures: never shown during normal application startup or written to the database.
    internal static void Validate(MainWindow window, string? preview)
    {
        var data=JsonNode.Parse("""{"real_vacancies":4,"questions_open":4,"confirmed_facts":14,"unconfirmed_facts":0,"drafts":0}""");
        var questions=JsonNode.Parse("""[{"status":"open","topic":"Управление командой","question":"Какой размер команды вы курировали и какие метрики эффективности использовали?"},{"status":"open","topic":"AI-автоматизация","question":"Есть ли опыт внедрения AI-решений в бизнес-процессы? Опишите конкретный кейс."},{"status":"open","topic":"CRM/ERP опыт","question":"Назовите конкретные CRM/ERP системы, которыми вы управляли в руководящей роли."}]""");
        var vacancies=JsonNode.Parse("""[{"title":"Руководитель IT-проектов (пример)","employer":"Тестовая компания","provenance":"PUBLIC_EXTERNAL"},{"title":"Руководитель проектов автоматизации (пример)","employer":"Тестовая компания","provenance":"PUBLIC_EXTERNAL"},{"title":"Руководитель внедрения (пример)","employer":"Тестовая компания","provenance":"PUBLIC_EXTERNAL"}]""");
        window.RenderOverview(data,questions,vacancies);
        var root=(Grid)window.Content;
        var sidebar=(Border)window.FindName("Sidebar");
        if (Math.Abs(root.Background.Opacity-.18)>.001 || Math.Abs(sidebar.Background.Opacity-.32)>.001) throw new InvalidOperationException("Default tint mismatch");
        window.AppearanceTransparency=95;
        if (Math.Abs(root.Background.Opacity-.05)>.001 || Math.Abs(sidebar.Background.Opacity-.19)>.001) throw new InvalidOperationException("Tint adjustment failed");
        window.AppearanceTransparency=40;
        if (Math.Abs(root.Background.Opacity-.60)>.001 || Math.Abs(sidebar.Background.Opacity-.74)>.001) throw new InvalidOperationException("Tint adjustment failed");
        window.AppearanceDimming=70;
        var dim=(Border)window.FindName("DimmingLayer");
        if(Math.Abs(dim.Opacity-.7)>.001 || Math.Abs(root.Background.Opacity-.6)>.001) throw new InvalidOperationException("Dimming must not change transparency");
        window.AppearanceTransparency=MainWindow.DefaultTransparency;
        if(Math.Abs(dim.Opacity-.7)>.001 || Math.Abs(root.Background.Opacity-.18)>.001) throw new InvalidOperationException("Transparency must not change dimming");
        window.AppearanceDimming=MainWindow.DefaultDimming;
        window.AppearanceTransparency=100;
        if(root.Background.Opacity!=0)throw new InvalidOperationException("Maximum transparency failed");
        window.AppearanceTransparency=0;
        if(root.Background.Opacity!=1)throw new InvalidOperationException("Opaque tint failed");
        window.AppearanceDimming=100;
        if(dim.Opacity!=1)throw new InvalidOperationException("Maximum dimming failed");
        window.AppearanceTransparency=MainWindow.DefaultTransparency;
        window.AppearanceDimming=MainWindow.DefaultDimming;
        var appearance=window.BuildAppearanceControls(false);
        var sliders=FindSliders(appearance).ToArray();
        var quickSliders=FindSliders(window.BuildAppearanceControls(true)).ToArray();
        if(sliders.Length!=2 || sliders.Any(s=>s.GetBindingExpression(System.Windows.Controls.Primitives.RangeBase.ValueProperty)==null)) throw new InvalidOperationException("Appearance sliders missing");
        sliders[0].SetCurrentValue(System.Windows.Controls.Primitives.RangeBase.ValueProperty,90d);
        sliders[0].GetBindingExpression(System.Windows.Controls.Primitives.RangeBase.ValueProperty)!.UpdateSource();
        if(Math.Abs(window.AppearanceTransparency-90)>.001) throw new InvalidOperationException("Transparency control binding failed");
        sliders[1].SetCurrentValue(System.Windows.Controls.Primitives.RangeBase.ValueProperty,35d);
        sliders[1].GetBindingExpression(System.Windows.Controls.Primitives.RangeBase.ValueProperty)!.UpdateSource();
        if(Math.Abs(window.AppearanceDimming-35)>.001 || Math.Abs(window.AppearanceTransparency-90)>.001) throw new InvalidOperationException("Dimming control binding failed");
        if(quickSliders.Length!=2||Math.Abs(quickSliders[0].Value-90)>.001||Math.Abs(quickSliders[1].Value-35)>.001)throw new InvalidOperationException("Quick appearance controls out of sync");
        var preferences=new AppearancePreferences(90,35);
        var preferenceTest=Path.Combine(LocalApi.FindRoot(AppContext.BaseDirectory),".cache","appearance-test-"+Guid.NewGuid().ToString("N")+".json");
        Directory.CreateDirectory(Path.GetDirectoryName(preferenceTest)!);
        try
        {
            preferences.Write(preferenceTest);
            if(AppearancePreferences.Read(preferenceTest)!=preferences)throw new InvalidOperationException("Appearance persistence failed");
        }
        finally {if(File.Exists(preferenceTest))File.Delete(preferenceTest);}
        window.AppearanceTransparency=MainWindow.DefaultTransparency;
        window.AppearanceDimming=MainWindow.DefaultDimming;
        ((TextBlock)window.FindName("ModeText")).Text="Предпросмотр";
        ((TextBlock)window.FindName("StatusText")).Text="Тестовый рендер · без подключения к БД";
        ((TextBlock)window.FindName("MaterialStatus")).Text="Fluent · тестовый рендер";
        // Offscreen layout with solid fallback. DWM compositing needs an actual interactive window.
        foreach (var (width,height) in new[] {(1040,660),(1560,920),(1920,1080),(3440,1440)})
        {
            root.Measure(new Size(width,height)); root.Arrange(new Rect(0,0,width,height)); root.UpdateLayout();
            if (root.ActualWidth!=width || root.ActualHeight!=height || root.DesiredSize.Width>width+1) throw new InvalidOperationException("Invalid layout");
            if (preview != null && width==1560)
            {
                var foreground=new RenderTargetBitmap(width,height,96,96,PixelFormats.Pbgra32); foreground.Render(root);
                var visual=new DrawingVisual();
                using(var dc=visual.RenderOpen())
                {
                    dc.DrawRectangle(new SolidColorBrush(Color.FromRgb(17,26,39)),null,new Rect(0,0,width,height));
                    dc.DrawImage(foreground,new Rect(0,0,width,height));
                }
                var bitmap=new RenderTargetBitmap(width,height,96,96,PixelFormats.Pbgra32);
                bitmap.Render(visual);
                var encoder=new PngBitmapEncoder(); encoder.Frames.Add(BitmapFrame.Create(bitmap));
                using var stream=File.Create(preview); encoder.Save(stream);
            }
        }
    }
    private static IEnumerable<Slider> FindSliders(DependencyObject node)
    {
        if(node is Slider slider)yield return slider;
        foreach(var child in LogicalTreeHelper.GetChildren(node).OfType<DependencyObject>())
            foreach(var item in FindSliders(child))yield return item;
    }
    internal static void ValidateAnalytics(MainWindow host,string? preview)
    {
        var report=DemoAnalytics.Build(30,new DateOnly(2026,11,21));
        var milestones=report["overview"]?["milestones"];
        if(report["source"]?.ToString()!="DEMO_SYNTHETIC"||(int?)report["overview"]?["applications_submitted"]!=56||(int?)milestones?["offer"]!=4||
            (int?)milestones?["invitation"]!=22||(int?)milestones?["interview_completed"]!=7||(int?)milestones?["viewed"]!=41||(int?)milestones?["rejection"]!=7)
            throw new InvalidOperationException("Demo report mismatch");
        var expectedOffers=new Dictionary<string,(int Salary,string Role,string Resume)>{
            {"Example Systems",(180000,"Руководитель группы внедрения","Head of Implementation")},
            {"Example Delivery",(200000,"Руководитель отдела внедрения","Head of Implementation")},
            {"Example Industries",(180000,"Head of IT","Head of IT / CRM")},
            {"Example Studio",(240000,"Senior IT Project Manager","IT Project Management")}};
        var actualOffers=report["records"]!.AsArray().Where(r=>r?["confirmed_salary_net"]!=null)
            .ToDictionary(r=>r!["employer"]!.ToString(),r=>((int)r!["confirmed_salary_net"]!,r["offer_role"]!.ToString(),r["resume_name"]!.ToString()));
        if(actualOffers.Count!=expectedOffers.Count||expectedOffers.Any(p=>!actualOffers.TryGetValue(p.Key,out var offer)||offer!=p.Value))throw new InvalidOperationException("Demo offer mismatch");
        if((int?)DemoAnalytics.Build(7)["overview"]?["applications_submitted"]>=56)throw new InvalidOperationException("Period not filtered");
        host.RenderAnalyticsPage();
        var page=(StackPanel)host.FindName("Page");
        static IEnumerable<T> Find<T>(DependencyObject node) where T:DependencyObject
        {
            if(node is T match)yield return match;
            foreach(var c in LogicalTreeHelper.GetChildren(node).OfType<DependencyObject>())
                foreach(var element in Find<T>(c))yield return element;
        }
        static string IndicatorColor(Ellipse indicator)=>((SolidColorBrush)indicator.Fill).Color.ToString();
        var indicator=Find<Ellipse>(page).Single();
        if(IndicatorColor(indicator)!="#FFFFD166"||!Equals(indicator.ToolTip,"Демонстрационные данные"))throw new InvalidOperationException("Demo source indicator missing");
        if(Find<TextBlock>(page).Any(t=>t.Text.StartsWith("DEMO ·")))throw new InvalidOperationException("Obsolete demo label");
        var targetLabel=Find<TextBlock>(page).Single(t=>t.Text=="Достигли 200 тыс. ₽");
        if(!Find<TextBlock>(LogicalTreeHelper.GetParent(targetLabel)).Any(t=>t.Text=="2 из 4"))throw new InvalidOperationException("Salary target mismatch");
        var realIndicator=new Ellipse();
        MainWindow.SetAnalyticsSourceIndicator(realIndicator,false,true,"Реальные данные");
        if(IndicatorColor(realIndicator)!="#FF65DCAA")throw new InvalidOperationException("Real source indicator color mismatch");
        if(Find<BiTrendChart>(page).Count()!=1||Find<BiDonutChart>(page).Count()!=1)throw new InvalidOperationException("BI charts missing");
        var buttons=Find<Button>(page).ToArray();
        buttons.Single(b=>Equals(b.Content,"Обновить отчёт")).RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
        if(Find<BiTrendChart>(page).Any())throw new InvalidOperationException("Demo remained after real refresh failure");
        if(IndicatorColor(indicator)!="#FF728196")throw new InvalidOperationException("Unavailable source must be neutral");
        if(buttons.Single(b=>Equals(b.Content,"CSV")).IsEnabled)throw new InvalidOperationException("Unloaded report exported");
        buttons.Single(b=>Equals(b.Content,"Демо")).RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
        if(!Find<BiTrendChart>(page).Any())throw new InvalidOperationException("Demo restore failed");
        if(IndicatorColor(Find<Ellipse>(page).Single())!="#FFFFD166")throw new InvalidOperationException("Demo source indicator not restored");
        if(MainWindow.DefaultDimming!=80)throw new InvalidOperationException("Wrong default dimming");
        ((TextBlock)host.FindName("PageTitle")).Text="Аналитика";
        ((TextBlock)host.FindName("PageSubtitle")).Text="Эффективность карьерного поиска";
        var content=(FrameworkElement)host.Content;
        foreach(var (w,h) in new[]{(1040,660),(1460,940),(1920,1080),(3440,1440)})
        {
            content.Measure(new Size(w,h));content.Arrange(new Rect(0,0,w,h));content.UpdateLayout();
            if(preview!=null&&w==1460)
            {
                var scene=new RenderTargetBitmap(w,h,96,96,PixelFormats.Pbgra32);scene.Render(content);
                var visual=new DrawingVisual();using(var dc=visual.RenderOpen()){dc.DrawRectangle(new SolidColorBrush(Color.FromRgb(17,26,39)),null,new Rect(0,0,w,h));dc.DrawImage(scene,new Rect(0,0,w,h));}
                var bitmap=new RenderTargetBitmap(w,h,96,96,PixelFormats.Pbgra32);bitmap.Render(visual);
                var encoder=new PngBitmapEncoder();encoder.Frames.Add(BitmapFrame.Create(bitmap));using var stream=File.Create(preview);encoder.Save(stream);
            }
        }
    }

}
