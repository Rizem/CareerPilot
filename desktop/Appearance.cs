using System.IO;
using System.Text.Json;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Data;
using System.Windows.Media;

namespace CareerPilot.Desktop;

public partial class MainWindow
{
    internal const double DefaultTransparency=82;
    internal const double DefaultDimming=80;

    public static readonly DependencyProperty AppearanceTransparencyProperty=DependencyProperty.Register(
        nameof(AppearanceTransparency),typeof(double),typeof(MainWindow),
        new FrameworkPropertyMetadata(DefaultTransparency,(d,_)=>((MainWindow)d).UpdateTransparency(),(d,v)=>ClampAppearance(v,0,100,DefaultTransparency)));
    public static readonly DependencyProperty AppearanceDimmingProperty=DependencyProperty.Register(
        nameof(AppearanceDimming),typeof(double),typeof(MainWindow),
        new FrameworkPropertyMetadata(DefaultDimming,(d,_)=>((MainWindow)d).UpdateDimming(),(d,v)=>ClampAppearance(v,0,100,DefaultDimming)));

    public double AppearanceTransparency { get=>(double)GetValue(AppearanceTransparencyProperty); set=>SetValue(AppearanceTransparencyProperty,value); }
    public double AppearanceDimming { get=>(double)GetValue(AppearanceDimmingProperty); set=>SetValue(AppearanceDimmingProperty,value); }
    private static double ClampAppearance(object v,double min,double max,double fallback) => v is double n && double.IsFinite(n)?Math.Clamp(n,min,max):fallback;

    private void UpdateTransparency()
    {
        if(Root is null || Sidebar is null)return;
        double tint=(100-AppearanceTransparency)/100;
        var root=Root.Background.CloneCurrentValue(); root.Opacity=tint; Root.Background=root;
        var sidebar=Sidebar.Background.CloneCurrentValue(); sidebar.Opacity=Math.Min(.85,tint+.14); Sidebar.Background=sidebar;
        static byte Alpha(double value)=>(byte)Math.Round(Math.Clamp(value,0,1)*255);
        var panels=new LinearGradientBrush(
            Color.FromArgb(Alpha(tint+.20),42,55,71),
            Color.FromArgb(Alpha(tint+.09),33,43,56),
            new Point(0,0),new Point(1,1));
        panels.Freeze();
        Application.Current.Resources["PanelMaterial"]=panels;
    }

    private void UpdateDimming()
    {
        if(DimmingLayer is not null)DimmingLayer.Opacity=AppearanceDimming/100;
    }

    private void OnAppearance(object sender,RoutedEventArgs e) => AppearancePopup.IsOpen=!AppearancePopup.IsOpen;

    internal UIElement BuildAppearanceControls(bool compact)
    {
        var panel=new StackPanel {Margin=compact?new Thickness(0):new Thickness(0,18,0,0)};
        if(compact)
        {
            var title=Text("Внешний вид",17,bold:true); title.Margin=new Thickness(0,0,0,12); panel.Children.Add(title);
        }
        var controls=new UniformGrid {Columns=compact?1:2};
        controls.Children.Add(AppearanceCard("Прозрачность","glass","Больше — меньше цветной подложки.",nameof(AppearanceTransparency),0,100,compact));
        controls.Children.Add(AppearanceCard("Затемнение","sun","Больше — темнее задний план.",nameof(AppearanceDimming),0,100,compact));
        panel.Children.Add(controls);
        var reset=new Button {Content="Сбросить настройки",Margin=new Thickness(0,10,0,0),HorizontalAlignment=HorizontalAlignment.Left};
        reset.Click+=(_,_)=>{AppearanceTransparency=DefaultTransparency;AppearanceDimming=DefaultDimming;};
        panel.Children.Add(reset);
        var hint=Text("Текст и иконки остаются чёткими. Значения сохраняются при закрытии.",11,true);
        hint.Margin=new Thickness(0,8,0,0);panel.Children.Add(hint);
        return panel;
    }

    private Border AppearanceCard(string title,string icon,string description,string property,double min,double max,bool compact)
    {
        var content=new StackPanel();
        var header=new Grid();
        header.ColumnDefinitions.Add(new ColumnDefinition {Width=new GridLength(28)});
        header.ColumnDefinitions.Add(new ColumnDefinition());
        header.ColumnDefinitions.Add(new ColumnDefinition {Width=GridLength.Auto});
        header.Children.Add(FluentIcons.Create(icon,20,Brush("#83B9FF")));
        var name=Text(title,14,bold:true);name.VerticalAlignment=VerticalAlignment.Center;Grid.SetColumn(name,1);header.Children.Add(name);
        var value=Text("",17,bold:true);value.Foreground=Brush("#9AC7FF");
        value.SetBinding(TextBlock.TextProperty,new Binding(property){Source=this,StringFormat="{0:0}%"});
        Grid.SetColumn(value,2);header.Children.Add(value);content.Children.Add(header);
        var note=Text(description,12,true);note.Margin=new Thickness(0,7,0,6);content.Children.Add(note);
        var slider=new Slider {Minimum=min,Maximum=max,TickFrequency=1,IsSnapToTickEnabled=true,IsMoveToPointEnabled=true,Margin=new Thickness(0,4,0,0),Tag=property};
        AutomationProperties.SetName(slider,title);
        slider.SetBinding(RangeBase.ValueProperty,new Binding(property){Source=this,Mode=BindingMode.TwoWay,UpdateSourceTrigger=UpdateSourceTrigger.PropertyChanged});
        content.Children.Add(slider);
        var limits=new Grid();limits.Children.Add(Text($"{min:0}%",11,true));
        var end=Text($"{max:0}%",11,true);end.HorizontalAlignment=HorizontalAlignment.Right;limits.Children.Add(end);content.Children.Add(limits);
        return new Border {Child=content,Padding=new Thickness(13),Margin=compact?new Thickness(0,0,0,8):new Thickness(0,0,8,0),CornerRadius=new CornerRadius(10),Background=Brush("#42212D40"),BorderBrush=Brush("#567B8EA7"),BorderThickness=new Thickness(1)};
    }

    private string? appearancePath;
    private AppearancePreferences savedAppearance=new(DefaultTransparency,DefaultDimming);

    private void LoadAppearance()
    {
        try
        {
            appearancePath=Path.Combine(LocalApi.FindRoot(AppContext.BaseDirectory),"data","desktop-appearance.json");
            var settings=AppearancePreferences.Read(appearancePath);
            if(settings is not null)
            {
                AppearanceTransparency=settings.Transparency;
                AppearanceDimming=settings.Dimming;
            }
        }
        catch (Exception ex) when(ex is IOException or UnauthorizedAccessException or JsonException or InvalidOperationException) { }
        // Apply even if the stored values match defaults.
        UpdateTransparency();UpdateDimming();
        savedAppearance=new(AppearanceTransparency,AppearanceDimming);
    }

    private void SaveAppearance()
    {
        var settings=new AppearancePreferences(AppearanceTransparency,AppearanceDimming);
        if(appearancePath is null||savedAppearance==settings)return;
        try
        {
            // Only UI preferences; no changes to SQLite or external requests.
            var directory=Path.GetDirectoryName(appearancePath);
            if(directory is null||!Directory.Exists(directory))return;
            settings.Write(appearancePath);
            savedAppearance=settings;
        }
        catch (Exception ex) when(ex is IOException or UnauthorizedAccessException) { }
    }
}

internal sealed record AppearancePreferences(double Transparency,double Dimming)
{
    internal static AppearancePreferences? Read(string path)
    {
        if(!File.Exists(path)||new FileInfo(path).Length>4096)return null;
        return JsonSerializer.Deserialize<AppearancePreferences>(File.ReadAllText(path));
    }

    internal void Write(string path)
    {
        var temp=path+"."+Guid.NewGuid().ToString("N")+".tmp";
        try
        {
            File.WriteAllText(temp,JsonSerializer.Serialize(this));
            File.Move(temp,path,overwrite:true);
        }
        finally
        {
            if(File.Exists(temp))File.Delete(temp);
        }
    }
}
