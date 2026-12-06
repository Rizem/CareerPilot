using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Text.Json;
using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Media;
using System.Windows.Threading;
using Microsoft.Win32;

namespace CareerPilot.Desktop;

public partial class MainWindow : Window
{
    private LocalApi? api;
    private string current = "overview";
    private bool busy, paused;
    private bool chatgptStatusLoading;
    private readonly DispatcherTimer chatgptTimer = new() { Interval = TimeSpan.FromSeconds(15) };
    private readonly Dictionary<string, Button> nav = new();
    private readonly Dictionary<int, int> approvalIds = new();
    private JsonNode? intakePreview, triageResult;
    private string vacancyQuery = "";
    private bool favoritesOnly;
    private readonly (string Id, string Title, string Icon, string Subtitle)[] sections =
    [
        ("overview", "Обзор", "\uE80F", "Твоя карьера, решения и следующие шаги"),
        ("agent", "Агент и знания", "\uE945", "Пополняемая память, вопросы, AI-анализ"),
        ("vacancies", "Вакансии", "\uE721", "Импорт, приоритеты и локальное избранное"),
        ("profiles", "Стратегии", "\uE9D9", "Поисковые профили, условия и результаты"),
        ("facts", "Мои знания", "\uE8A5", "Проверенные факты и документы Master Profile"),
        ("resumes", "Резюме", "\uE8A1", "Версии, проверка изменений и экспорт"),
        ("applications", "Отклики", "\uE724", "Черновики и история решений"),
        ("inbox", "Переписка", "\uE715", "Входящие наблюдения и черновики ответов"),
        ("analytics", "Аналитика", "\uE9D2", "Подтверждённая воронка и результаты"),
        ("jobs", "Автономность", "\uE787", "Локальные задачи и резервное копирование"),
        ("settings", "Настройки", "\uE713", "Модели, доступ MCP и системные материалы"),
        ("audit", "Журнал", "\uE81C", "История локальных операций")
    ];

    public MainWindow()
    {
        InitializeComponent();
        foreach (var item in sections)
        {
            string? group = item.Id switch { "overview" => "РАБОЧЕЕ ПРОСТРАНСТВО", "facts" => "МОЯ КАРЬЕРА", "analytics" => "УПРАВЛЕНИЕ", _ => null };
            if (group != null) { var h = Text(group, 12, true); h.Margin = new Thickness(13, 14, 0, 8); Navigation.Children.Add(h); }
            var number = item;
            var row = new Grid(); row.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(36) }); row.ColumnDefinitions.Add(new ColumnDefinition());
            var icon = FluentIcons.Create(item.Id, 21); icon.HorizontalAlignment = HorizontalAlignment.Left;
            var label = Text(item.Title, 15); label.VerticalAlignment = VerticalAlignment.Center; Grid.SetColumn(label, 1); row.Children.Add(icon); row.Children.Add(label);
            var button = new Button { Content = row, Style = (Style)FindResource("NavButton"), Tag = item.Id == current ? "active" : "inactive" };
            button.Click += async (_, _) => await Navigate(number.Id);
            Navigation.Children.Add(button); nav[item.Id] = button;
        }
        RefreshButton.Content = FluentIcons.Create("refresh", 18);
        AppearanceButton.Content = FluentIcons.Create("tune", 18);
        AppearancePopupContent.Child = BuildAppearanceControls(true);
        StatusIcon.Content = FluentIcons.Create("monitor", 18, Brush("#B3C1D2"));
        DryRunIcon.Content = FluentIcons.Create("info", 17, Brush("#B3C1D2"));
        NoticeIcon.Content = FluentIcons.Create("warning", 19, Brush("#EAB35E"));
        SetPauseVisual(false);
        ModeText.Text = "Подключение…"; ModeText.Foreground = ModeDot.Fill = SidebarDot.Fill = Brush("#8595AB");
        SourceInitialized += (_, _) => { LoadAppearance(); ApplyMaterial(true); };
        chatgptTimer.Tick += async (_, _) => await RefreshChatGPTStatus();
        Loaded += async (_, _) => { await Connect(); chatgptTimer.Start(); };
        Closed += (_, _) => { chatgptTimer.Stop(); SaveAppearance(); api?.Dispose(); };
        Closing += (_, e) => { if (busy) { e.Cancel = true; MessageBox.Show(this, "Дождитесь завершения локальной операции перед закрытием.", "CareerPilot", MessageBoxButton.OK, MessageBoxImage.Information); } };
    }
    private void ApplyMaterial(bool acrylic)
    {
        var ok = Backdrop.Apply(this, acrylic);
        if (!ok) ApplySolidMaterial();
        else Background = Brushes.Transparent;
        MaterialStatus.Text = ok ? (acrylic ? "Desktop Acrylic" : "Mica • Windows 11") : "Fluent • сплошной фон";
    }
    private void ApplySolidMaterial()
    {
        Backdrop.Clear(this);
        Background = Brush("#111A27");
        MaterialStatus.Text = "Fluent • сплошной фон";
    }
    private async Task Connect()
    {
        await Execute(async () => { api ??= new LocalApi(); await api.Connect(); await LoadPage(); }, "Подключение к локальному ядру…", connection: true);
    }
    private async Task Navigate(string id)
    {
        if (busy) return;
        current = id;
        await Execute(LoadPage, "Загрузка раздела…");
    }
    private async Task Execute(Func<Task> action, string loading = "Выполняется локальная операция…", bool connection = false)
    {
        if (busy) return;
        busy = true; Navigation.IsEnabled = Page.IsEnabled = PauseButton.IsEnabled = false; StatusText.Text = loading;
        try { await action(); StatusText.Text = $"Локальное ядро подключено · {DateTime.Now:HH:mm:ss}"; SetPauseVisual(paused); }
        catch (Exception ex)
        {
            StatusText.Text = "Операция не выполнена";
            if (connection) { ModeText.Text = "Нет подключения"; ModeText.Foreground = ModeDot.Fill = SidebarDot.Fill = Brush("#E8AA51"); }
            if (connection || Page.Children.Count == 0)
            {
                Page.Children.Clear(); var error = Card("Не удалось подключиться", ex.Message);
                error.Children.Add(Action("Повторить", async () => { api ??= new LocalApi(); await api.Connect(); await LoadPage(); }, true));
                Page.Children.Add(Frame(error));
            }
            else MessageBox.Show(this, ex.Message, "CareerPilot · ошибка", MessageBoxButton.OK, MessageBoxImage.Warning);
        }
        finally { busy = false; Navigation.IsEnabled = Page.IsEnabled = PauseButton.IsEnabled = true; _ = RefreshChatGPTStatus(); }
    }
    private async Task LoadPage()
    {
        if (api == null) throw new InvalidOperationException("Локальное ядро недоступно.");
        var info = sections.First(s => s.Id == current);
        PageTitle.Text = info.Title; PageSubtitle.Text = info.Subtitle;
        SectionLabel.Text = current switch { "facts" or "resumes" or "applications" or "inbox" => "МОЯ КАРЬЕРА", "analytics" or "jobs" or "settings" or "audit" => "УПРАВЛЕНИЕ", _ => "РАБОЧЕЕ ПРОСТРАНСТВО" };
        foreach (var (id, button) in nav) button.Tag = id == current ? "active" : "inactive";
        var state = await api.Get("status"); paused = Bool(state, "paused");
        await RefreshChatGPTStatus();
        SetPauseVisual(paused);
        NoticeText.Text = paused ? "Глобальная пауза включена. Внешние действия отключены." : "Внешние отклики и сообщения отключены. Все операции — локальные.";
        Notice.Visibility = paused ? System.Windows.Visibility.Visible : System.Windows.Visibility.Collapsed;
        Page.Children.Clear();
        switch (current)
        {
            case "overview": await Overview(); break; case "agent": await Agent(); break;
            case "vacancies": await Vacancies(); break; case "profiles": await Profiles(); break;
            case "facts": await Facts(); break; case "resumes": await Resumes(); break;
            case "applications": await Applications(); break; case "inbox": await Inbox(); break;
            case "analytics": await Analytics(); break; case "jobs": await Jobs(); break;
            case "settings": await Settings(); break; case "audit": await Audit(); break;
        }
        PageScroll.ScrollToTop();
    }
    private void SetPauseVisual(bool isPaused)
    {
        var content = new StackPanel { Orientation = Orientation.Horizontal, VerticalAlignment = VerticalAlignment.Center };
        var icon = FluentIcons.Create(isPaused ? "play" : "pause", 18); icon.Margin = new Thickness(0,0,9,0);
        content.Children.Add(icon); content.Children.Add(Text(isPaused ? "Продолжить" : "Пауза", 14));
        PauseButton.Content = content;
        ModeText.Text = isPaused ? "На паузе" : "Локальный режим";
        ModeText.Foreground = ModeDot.Fill = SidebarDot.Fill = Brush(isPaused ? "#EAB35E" : "#28CBA5");
    }
    private async void OnPause(object sender, RoutedEventArgs e) => await Execute(async () => { await api!.Post(paused ? "settings/resume" : "settings/pause"); await LoadPage(); });
    private async void OnRefresh(object sender, RoutedEventArgs e) => await Execute(async () => { api ??= new LocalApi(); await api.Connect(); await LoadPage(); });
    private async void OnChatGPTSettings(object sender, RoutedEventArgs e) => await Navigate("settings");

    private static string ChatGPTStateLabel(JsonNode? status) => S(status,"connection_state") switch
    {
        "verified" => Bool(status,"consent") ? "Подключён" : "Подключён · нужно согласие",
        "signed_in" => "Вход сохранён",
        "authorizing" => "Авторизация…",
        "permission_required" => "Нет разрешения подписки",
        "refresh_required" => "Обновить сессию",
        "reauth_required" => "Войти повторно",
        "check_failed" => "Ошибка проверки",
        "disconnected" => "Не подключён",
        _ => "Статус неизвестен"
    };

    private static string ChatGPTPercent(JsonNode? period)
    {
        var limit=Num(period,"limit");var used=Num(period,"counted");
        return limit>0 ? $"{Math.Round(100.0*used/limit):N0}%" : "выкл.";
    }
    private static string ChatGPTCheckedAt(JsonNode? status, string key="last_verified_at") =>
        double.TryParse(S(status,key),NumberStyles.Float,CultureInfo.InvariantCulture,out var seconds) && seconds>0 && seconds<253402300799
        ? DateTimeOffset.FromUnixTimeSeconds((long)seconds).ToLocalTime().ToString("dd.MM HH:mm") : "не проверено";

    private void ApplyChatGPTStatus(JsonNode? status)
    {
        var state=S(status,"connection_state");var inference=status?["last_inference"];
        var limited=S(inference,"state")=="limited";
        var budget=status?["local_budget"];
        ChatGPTStatusText.Text="ChatGPT: "+ChatGPTStateLabel(status);
        ChatGPTDot.Fill=Brush(state=="verified"&&Bool(status,"consent")&&!limited?"#28CBA5":state=="disconnected"?"#E87878":state=="—"?"#8595AB":"#EAB35E");
        ChatGPTBudgetText.Text=budget is not null && Bool(status,"signed_in")?$"Бюджет CP: день {ChatGPTPercent(budget["daily"])} · мес. {ChatGPTPercent(budget["monthly"])}":"Лимиты подписки: в ChatGPT";
        var diagnostic=status?["authorization_diagnostic"];
        ChatGPTLimitText.Text=Bool(diagnostic,"failed")?"Ошибка: открой подробности":state=="authorizing"?"Ожидается возврат браузера":limited?"Последний запрос: ограничен":state=="verified"?$"Проверено: {ChatGPTCheckedAt(status)}":"Лимиты тарифа: в ChatGPT";
        ChatGPTStatusButton.ToolTip=$"{ChatGPTStateLabel(status)}\nМодель: {S(status,"model")}\nПоследняя успешная проверка: {ChatGPTCheckedAt(status)}\nЦифры бюджета относятся только к CareerPilot, не к подписке. Нажми для подробностей.";
    }
    private async Task RefreshChatGPTStatus()
    {
        if(api is null || chatgptStatusLoading)return;
        chatgptStatusLoading=true;
        try { ApplyChatGPTStatus(await api.Get("integrations/chatgpt/status")); }
        catch { ApplyChatGPTStatus(null); }
        finally { chatgptStatusLoading=false; }
    }

    private static SolidColorBrush Brush(string value) => new((Color)ColorConverter.ConvertFromString(value));
    private static TextBlock Text(string value, double size = 14, bool muted = false, bool bold = false) => new() { Text = value, FontSize = size, Foreground = Brush(muted ? "#B3C1D2" : "#F4F7FA"), FontWeight = bold ? FontWeights.SemiBold : FontWeights.Normal, TextWrapping = TextWrapping.Wrap, LineHeight = size * 1.32 };
    private static string S(JsonNode? item, string key, string fallback = "—") => item is JsonObject obj && obj[key] is { } n ? n.ToString() : fallback;
    private static string Truncate(string value, int length) => value.Length <= length ? value : value[..length] + "…";
    private static bool Bool(JsonNode? item, string key) => bool.TryParse(S(item, key, "false"), out var value) && value;
    private static int Num(JsonNode? item, string key) => int.TryParse(S(item, key), out var n) ? n : 0;
    private static IEnumerable<JsonNode> Rows(JsonNode? n) => n is JsonArray a ? a.OfType<JsonNode>() : Enumerable.Empty<JsonNode>();
    private static IEnumerable<JsonNode> Rows(JsonNode? n, string key) => n is JsonObject o ? Rows(o[key]) : Enumerable.Empty<JsonNode>();
    private static string Json(JsonNode? node) => node?.ToJsonString(new JsonSerializerOptions { WriteIndented = true, Encoder = System.Text.Encodings.Web.JavaScriptEncoder.UnsafeRelaxedJsonEscaping }) ?? "—";
    private static string Money(JsonNode? v) { var lo = Num(v, "salary_from_net"); var hi = Num(v, "salary_to_net"); return lo > 0 || hi > 0 ? $"{(lo > 0 ? lo.ToString("N0") : "—")} – {(hi > 0 ? hi.ToString("N0") : "—")} ₽ net" : "Доход не указан"; }
    private static StackPanel Card(string title, string? desc = null)
    {
        var p = new StackPanel(); if (title.Length > 0) p.Children.Add(Text(title, 18, bold: true));
        if (!string.IsNullOrWhiteSpace(desc)) { var t = Text(desc, 13, true); t.Margin = new Thickness(0, 6, 0, 10); p.Children.Add(t); }
        return p;
    }
    private static Border Frame(UIElement content)
    {
        var frame=new Border { Child=content, BorderBrush=(Brush)Application.Current.FindResource("Stroke"), BorderThickness=new Thickness(1), CornerRadius=new CornerRadius(12), Padding=new Thickness(20), Margin=new Thickness(0,0,0,16) };
        frame.SetResourceReference(Border.BackgroundProperty,"PanelMaterial");
        HoverMotion.AttachCard(frame);
        return frame;
    }
    private void Add(StackPanel card) => Page.Children.Add(Frame(card));
    // Long editors stay out of the primary list until the user explicitly expands them.
    private void AddFolded(StackPanel card, string title, string? subtitle = null, bool open = false)
    {
        var header = new StackPanel(); header.Children.Add(Text(title, 15, bold: true));
        if (!string.IsNullOrWhiteSpace(subtitle)) { var t = Text(subtitle, 12, true); t.Margin = new Thickness(0,4,0,0); header.Children.Add(t); }
        if (card.Children.Count > 0 && card.Children[0] is TextBlock h && h.Text == title) h.Visibility = System.Windows.Visibility.Collapsed;
        var expander = new Expander { Header = header, Content = card, IsExpanded = open, HorizontalContentAlignment = HorizontalAlignment.Stretch };
        var frame = Frame(expander); frame.Padding = new Thickness(14,8,14,8); frame.Margin = new Thickness(0,0,0,8); Page.Children.Add(frame);
    }
    private void Heading(string s) { var t = Text(s, 20, bold: true); t.Margin = new Thickness(0, 12, 0, 9); Page.Children.Add(t); }
    private static TextBlock Line(string s, bool muted = false) { var t = Text(s, 14, muted); t.Margin = new Thickness(0, 6, 0, 4); return t; }
    private static TextBox Input(string text = "", bool multi = false) => new() { Text = text, MinWidth = 140, MinHeight = multi ? 86 : 34, AcceptsReturn = multi, TextWrapping = multi ? TextWrapping.Wrap : TextWrapping.NoWrap, VerticalScrollBarVisibility = multi ? ScrollBarVisibility.Auto : ScrollBarVisibility.Disabled, Margin = new Thickness(0, 3, 0, 9), Padding = new Thickness(9, 5, 9, 5), MaxLength = multi ? 500000 : 3000 };
    private static void Field(StackPanel p, string title, UIElement input) { p.Children.Add(Text(title, 12, true)); p.Children.Add(input); }
    private static ComboBox Choice(IEnumerable<(string Id, string Label)> items, string? selected = null)
    {
        var box = new ComboBox { MinWidth = 180, MinHeight = 34, Margin = new Thickness(0, 3, 0, 9), DisplayMemberPath = "Label", SelectedValuePath = "Id" };
        box.ItemsSource = items.Select(i => new Option(i.Id, i.Label)).ToList(); box.SelectedIndex = box.Items.Count > 0 ? 0 : -1;
        if (selected != null && box.Items.OfType<Option>().Any(o => o.Id == selected)) box.SelectedValue = selected;
        return box;
    }
    private sealed record Option(string Id, string Label);
    private static string Selected(ComboBox box) => (box.SelectedItem as Option)?.Id ?? throw new InvalidOperationException("Выберите значение.");
    private static int SelectedId(ComboBox box) => int.Parse(Selected(box), CultureInfo.InvariantCulture);
    private static CheckBox Check(string title, bool value = false) => new() { Content = title, IsChecked = value, Margin = new Thickness(0, 6, 0, 9) };
    private Button Action(string title, Func<Task> work, bool primary = false)
    {
        var b = new Button { Content = title, Padding = new Thickness(13, 8, 13, 8), Margin = new Thickness(0, 6, 8, 0) };
        if (primary) b.Style = (Style)FindResource("AccentButton");
        b.Click += async (_, _) => await Execute(work); return b;
    }
    private static WrapPanel Actions(params UIElement[] elements) { var w = new WrapPanel { Margin = new Thickness(0, 7, 0, 0) }; foreach (var x in elements) w.Children.Add(x); return w; }
    private async Task Mutate(string path, object? data = null) { await api!.Post(path, data); await LoadPage(); }
    private static Expander Details(string title, string text) => new() { Header = title, Content = new TextBox { Text = text, IsReadOnly = true, TextWrapping = TextWrapping.Wrap, BorderThickness = new Thickness(0), Background = Brushes.Transparent, MaxHeight = 380, VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Margin = new Thickness(4, 8, 0, 0) }, Margin = new Thickness(0, 5, 0, 5) };
    private static string? PickFile(string filter) { var d = new OpenFileDialog { Filter = filter, CheckFileExists = true }; return d.ShowDialog() == true ? d.FileName : null; }
    private async Task Save(string route, string filename)
    {
        var d = new SaveFileDialog { FileName = filename, AddExtension = true, OverwritePrompt = true }; if (d.ShowDialog(this) != true) return;
        var bytes = await api!.Download(route); await File.WriteAllBytesAsync(d.FileName, bytes);
        ShowDialog("Файл сохранён", d.FileName);
    }
    private void ShowDialog(string title, string content)
    {
        var panel = Card(title, content); var dialog = new Window { Owner = this, Title = title, Width = 530, SizeToContent = SizeToContent.Height, WindowStartupLocation = WindowStartupLocation.CenterOwner, ResizeMode = ResizeMode.NoResize, Content = Frame(panel), Background = Brush("#18283D"), Icon = (ImageSource)FindResource("CareerPilotBrand") };
        var button = new Button { Content = "Закрыть", HorizontalAlignment = HorizontalAlignment.Right, Padding = new Thickness(14, 8, 14, 8), Margin = new Thickness(0, 12, 0, 0) }; button.Click += (_, _) => dialog.Close(); panel.Children.Add(button);
        dialog.SourceInitialized += (_, _) => Backdrop.Apply(dialog, acrylic: true); dialog.ShowDialog();
    }
    private static void OpenOriginal(string url)
    {
        if (Uri.TryCreate(url, UriKind.Absolute, out var u) && u.Scheme == "https" && (u.Host == "hh.ru" || u.Host.EndsWith(".hh.ru", StringComparison.OrdinalIgnoreCase)) && u.UserInfo.Length == 0 && u.IsDefaultPort)
            Process.Start(new ProcessStartInfo(u.AbsoluteUri) { UseShellExecute = true });
        else throw new InvalidOperationException("Адрес вакансии недоступен.");
    }
    private static void Copy(string s) { if (!string.IsNullOrEmpty(s)) Clipboard.SetText(s); }
}
