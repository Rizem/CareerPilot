using System.IO;
using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Media;

namespace CareerPilot.Desktop;

public partial class MainWindow
{
    private static ComboBox ProfilesChoice(JsonNode? profiles, string? selected = null) => Choice(Rows(profiles).Where(p => Bool(p, "enabled")).Select(p => (S(p, "id"), S(p, "name"))), selected);
    private new static ComboBox Visibility(string value = "private") => Choice([("private", "Личный"), ("public", "Публичный для резюме"), ("nda", "Под NDA")], value);
    private async Task Overview()
    {
        var d = await api!.Get("agent/dashboard");
        var questions = await api.Get("agent/questions"); var vacancies = await api.Get("vacancies?limit=12");
        RenderOverview(d, questions, vacancies);
    }
    internal void RenderOverview(JsonNode? d, JsonNode? questions, JsonNode? vacancies)
    {
        var blue = Brush("#83B9FF");
        var confirmed = Num(d,"confirmed_facts"); var missing = Num(d,"unconfirmed_facts"); var total = confirmed + missing;
        var hero = new Grid { MinHeight = 146 };
        hero.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(3, GridUnitType.Star) });
        hero.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(2, GridUnitType.Star) });
        var introLayout = new Grid { Margin = new Thickness(0,0,24,0) };
        introLayout.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(72) });
        introLayout.ColumnDefinitions.Add(new ColumnDefinition());
        var badge = new Border { Width = 56, Height = 56, CornerRadius = new CornerRadius(13), Background = Brush("#68406EA9"), BorderBrush = Brush("#79618DCA"), BorderThickness = new Thickness(1), Child = FluentIcons.Create("vacancies",30,blue), VerticalAlignment = VerticalAlignment.Top, HorizontalAlignment = HorizontalAlignment.Left };
        introLayout.Children.Add(badge);
        var intro = new StackPanel { VerticalAlignment = VerticalAlignment.Center };
        var top = Text("КАРЬЕРНЫЙ ПОИСК", 12, bold: true); top.Foreground = blue; intro.Children.Add(top);
        var headline = Text("Следующий шаг в карьере", 26, bold: true); headline.FontFamily = new FontFamily("Segoe UI Variable Display, Segoe UI"); headline.Margin = new Thickness(0,4,0,5); intro.Children.Add(headline);
        intro.Children.Add(Text("Собери факты о своём опыте, оцени возможности и подготовь сильные отклики.", 14,true));
        var openAgent = Action("Открыть агента", () => NavigateCore("agent"), true);
        var actionContent = new StackPanel { Orientation=Orientation.Horizontal }; actionContent.Children.Add(Text("Открыть агента",14,bold:true)); var arrow = FluentIcons.Create("arrow",17); arrow.Margin=new Thickness(10,0,0,0); actionContent.Children.Add(arrow); openAgent.Content=actionContent; openAgent.Padding=new Thickness(19,10,19,10);
        var openVacancies = Action("Вакансии", () => NavigateCore("vacancies")); openVacancies.Padding=new Thickness(19,10,19,10);
        var batch=Action("Подготовить 20 откликов",PreparePilotBatch,true); batch.Padding=new Thickness(19,10,19,10);
        var buttons=Actions(batch,openAgent,openVacancies); buttons.Margin=new Thickness(0,9,0,0); intro.Children.Add(buttons);
        intro.Children.Add(Text("По импортированным вакансиям HH. Отправка — после твоей проверки.",12,true));
        Grid.SetColumn(intro,1); introLayout.Children.Add(intro); hero.Children.Add(introLayout);
        var knowledge = new StackPanel { VerticalAlignment=VerticalAlignment.Center, Margin=new Thickness(28,0,0,0) };
        knowledge.Children.Add(Text("Готовность базы знаний", 14, bold: true));
        var percent=Text(total > 0 ? $"{Math.Round(confirmed * 100.0 / total)}%" : "—", 38,bold:true); percent.Margin=new Thickness(0,4,0,4); knowledge.Children.Add(percent);
        knowledge.Children.Add(new ProgressBar { Minimum=0, Maximum=Math.Max(1,total), Value=confirmed, Style=(Style)FindResource("KnowledgeProgress"), Margin=new Thickness(0,5,0,12) });
        knowledge.Children.Add(Text($"{confirmed} из {total} фактов подтверждено",13,true));
        var divider = new Border { BorderBrush=Brush("#667D8CA0"), BorderThickness=new Thickness(1,0,0,0), Child=knowledge, Margin=new Thickness(0,4,0,4) };
        Grid.SetColumn(divider,1); hero.Children.Add(divider);
        var banner=Frame(hero); banner.Padding=new Thickness(24,23,25,21); banner.Margin=new Thickness(0,0,0,18); Page.Children.Add(banner);
        var metrics = new UniformGrid { Columns=4, Margin=new Thickness(-7,0,-7,4) };
        foreach (var (label, key, note, icon, section) in new[] { ("Вакансии","real_vacancies","Реальные наблюдения","vacancies","vacancies"), ("Вопросы","questions_open","Ждут ответа","question","agent"), ("Факты","confirmed_facts","Подтверждено","file","facts"), ("Черновики","drafts","В работе","applications","applications") })
        {
            var tile = new Grid(); tile.ColumnDefinitions.Add(new ColumnDefinition { Width=new GridLength(47) }); tile.ColumnDefinitions.Add(new ColumnDefinition()); tile.ColumnDefinitions.Add(new ColumnDefinition {Width=new GridLength(17)});
            var itemIcon=FluentIcons.Create(icon,29,blue); itemIcon.VerticalAlignment=VerticalAlignment.Top; itemIcon.HorizontalAlignment=HorizontalAlignment.Left; itemIcon.Margin=new Thickness(0,3,0,0); tile.Children.Add(itemIcon);
            var details=new StackPanel(); details.Children.Add(Text(label,14,bold:true)); var n=Text(S(d,key),31,bold:true); n.Margin=new Thickness(0,2,0,1); details.Children.Add(n); details.Children.Add(Text(note,13,true)); Grid.SetColumn(details,1); tile.Children.Add(details);
            var chevron=FluentIcons.Create("chevron",16,Brush("#D5E2F4")); Grid.SetColumn(chevron,2); tile.Children.Add(chevron);
            var button=Action(label,()=>NavigateCore(section)); button.Content=tile; button.Style=(Style)FindResource("TileButton"); button.Margin=new Thickness(7,0,7,10); button.Padding=new Thickness(20,15,15,15); button.MinHeight=112; button.ToolTip=$"Открыть раздел «{label}»"; metrics.Children.Add(button);
        }
        Page.Children.Add(metrics);
        Heading("В фокусе");
        var grid=new Grid(); grid.ColumnDefinitions.Add(new ColumnDefinition()); grid.ColumnDefinitions.Add(new ColumnDefinition());
        grid.RowDefinitions.Add(new RowDefinition { Height=GridLength.Auto }); grid.RowDefinitions.Add(new RowDefinition {Height=GridLength.Auto});
        var left=FocusCard("target","Требует внимания",$"{S(d,"questions_open")} открытых вопросов · {missing} фактов для проверки",blue);
        var open=Rows(questions).Where(q=>S(q,"status")=="open").Take(3).ToList();
        foreach(var q in open) left.Children.Add(FocusRow(S(q,"question"),S(q,"topic"),"agent",false));
        if(open.Count==0) left.Children.Add(FocusRow("Открытых вопросов нет.","Посмотреть память и историю","agent",false));
        var leftFrame=Frame(left); leftFrame.Padding=new Thickness(16,15,16,10); leftFrame.Margin=new Thickness(0,0,8,14); grid.Children.Add(leftFrame);
        var right=FocusCard("clock","Последние возможности","Из твоего локального каталога",blue);
        var recent=Rows(vacancies).Where(v=>S(v,"provenance")!="DEMO").Take(3).ToList();
        foreach(var v in recent) right.Children.Add(FocusRow(S(v,"title"),$"{S(v,"employer")} · {Money(v)}","vacancies",true));
        if(recent.Count==0)right.Children.Add(FocusRow("Пока нет реальных вакансий.","Открыть каталог и импорт","vacancies",false));
        var rightFrame=Frame(right); rightFrame.Padding=new Thickness(16,15,16,10); rightFrame.Margin=new Thickness(8,0,0,14); Grid.SetColumn(rightFrame,1); grid.Children.Add(rightFrame); Page.Children.Add(grid);
        // Avoid truncated metrics/rows in smaller snapped windows.
        grid.SizeChanged += (_,e) => {
            var compact=e.NewSize.Width<850; metrics.Columns=compact?2:4;
            grid.ColumnDefinitions[1].Width=compact?new GridLength(0):new GridLength(1,GridUnitType.Star);
            Grid.SetColumn(rightFrame,compact?0:1); Grid.SetRow(rightFrame,compact?1:0);
            leftFrame.Margin=compact?new Thickness(0,0,0,14):new Thickness(0,0,8,14);
            rightFrame.Margin=compact?new Thickness(0,0,0,14):new Thickness(8,0,0,14);
        };
    }
    private Task NavigateCore(string id) { current=id; return LoadPage(); }
    private Task PreparePilotBatch()=>PreparePilotBatch(20,false);
    private Task TestPilotBatch()=>PreparePilotBatch(10,true);
    private async Task PreparePilotBatch(int target,bool testMode)
    {
        var attempted=new HashSet<int>();
        var ready=new List<string>();
        var rejected=new List<string>();
        string stop="";
        while(ready.Count<target && attempted.Count<(testMode?target:1000))
        {
            StatusText.Text=$"Подготовлено {ready.Count}/{target} · проверено {attempted.Count} · анализ следующей вакансии…";
            JsonNode? result;
            try { result=await api!.Post("agent/pilot-batch-step",new{attempted=attempted.ToArray()}); }
            catch(Exception ex) { stop=ex.Message; break; }
            var state=S(result,"status");
            if(state=="exhausted") { stop=$"Доступные вакансии закончились. Отсеяно до анализа: {Num(result,"blocked_count")}."; break; }
            var id=Num(result,"vacancy_id");
            if(id<=0 || !attempted.Add(id)) { stop="Не удалось получить следующую уникальную вакансию."; break; }
            var name=$"{S(result,"title")} — {S(result,"employer")}";
            if(state=="draft_ready") ready.Add($"#{Num(result,"application_id")} · {name} · {S(result,"resume_family")}");
            else rejected.Add($"{name}: {S(result,"reason","требуется проверка")}");
            if(state=="model_error") { stop="Подготовка приостановлена: "+S(result,"reason"); break; }
        }
        await NavigateCore("applications");
        var summary=testMode?$"Проверено {attempted.Count} из {target} вакансий; готово {ready.Count}. Отправки на HH не выполнялись.":$"Готово {ready.Count} из {target}. Это локальные отклики для проверки, не отправка на HH.";
        if(ready.Count>0)summary+="\n\nГотовые:\n"+string.Join("\n",ready);
        if(rejected.Count>0)summary+="\n\nНе готовы:\n"+string.Join("\n",rejected);
        if(stop.Length>0)summary+="\n\n"+stop;
        if(!testMode&&ready.Count<target)summary+="\nНедостающие отклики не заменены неподходящими. При нехватке данных импортируй дополнительные полные вакансии HH и повтори запуск.";
        ShowDialog("Пакет откликов",summary);
    }
    private static StackPanel FocusCard(string icon,string title,string subtitle,Brush blue)
    {
        var panel=new StackPanel(); var header=new Grid {Margin=new Thickness(8,0,8,10)};
        header.ColumnDefinitions.Add(new ColumnDefinition {Width=new GridLength(48)}); header.ColumnDefinitions.Add(new ColumnDefinition());
        var symbol=FluentIcons.Create(icon,29,blue); symbol.VerticalAlignment=VerticalAlignment.Top; symbol.HorizontalAlignment=HorizontalAlignment.Left; header.Children.Add(symbol);
        var text=new StackPanel(); text.Children.Add(Text(title,19,bold:true)); var sub=Text(subtitle,13,true); sub.Margin=new Thickness(0,4,0,0); text.Children.Add(sub); Grid.SetColumn(text,1); header.Children.Add(text); panel.Children.Add(header); return panel;
    }
    private UIElement FocusRow(string title,string subtitle,string section,bool emphasis)
    {
        var panel=new StackPanel(); panel.Children.Add(new Border {Height=1,Background=Brush("#426F8297")});
        var layout=new Grid(); layout.ColumnDefinitions.Add(new ColumnDefinition()); layout.ColumnDefinitions.Add(new ColumnDefinition{Width=new GridLength(18)});
        var text=new StackPanel(); var heading=Text(title,14,bold:emphasis); heading.TextTrimming=TextTrimming.CharacterEllipsis; heading.MaxHeight=39; text.Children.Add(heading);
        var sub=Text(subtitle,12,true); sub.TextTrimming=TextTrimming.CharacterEllipsis; sub.MaxHeight=18; sub.Margin=new Thickness(0,4,0,0); text.Children.Add(sub); layout.Children.Add(text);
        var arrow=FluentIcons.Create("chevron",15,Brush("#CBD8EA")); Grid.SetColumn(arrow,1); layout.Children.Add(arrow);
        var button=Action(title,()=>NavigateCore(section)); button.Content=layout; button.Style=(Style)FindResource("RowButton"); button.Margin=new Thickness(0,1,0,1); button.Padding=new Thickness(9,7,9,7); button.MinHeight=66; button.ToolTip=title; panel.Children.Add(button); return panel;
    }
    private async Task Agent()
    {
        var questions = await api!.Get("agent/questions"); var runs = await api.Get("agent/runs");
        var readiness=await api.Get("agent/pilot-status");
        var chat=await api.Get("integrations/chatgpt/status");
        var pilot=Card("Рабочий пилот HH", "Анализ и RAG-черновики выполняются локально. Отклики и ответы передаются через обычный браузер после твоей проверки; автоподключение браузера не настроено.");
        pilot.Children.Add(Line($"ChatGPT: {ChatGPTStateLabel(chat)} · модель: {S(chat,"model")} · Локальная LLM: {(Bool(readiness,"local_configured")?"настроена":"не настроена")}"));
        if(S(readiness,"chatgpt_error","")!="")pilot.Children.Add(Line(S(readiness,"chatgpt_error"),true));
        pilot.Children.Add(Line($"Снимок резюме HH: {S(readiness,"hh_observed_at","нет данных")}",true));
        pilot.Children.Add(Action("Подготовить 20 откликов",PreparePilotBatch,true));
        pilot.Children.Add(Action("Тест на 10 вакансиях",TestPilotBatch));
        foreach(var title in Rows(readiness,"hh_titles"))pilot.Children.Add(Line(title.ToString(),true));
        foreach(var family in Rows(readiness,"families"))pilot.Children.Add(Line($"{S(family,"family")} · утверждено локально: {Num(family,"approved_versions")} · на проверке: {Num(family,"pending_changes")}"));
        pilot.Children.Add(Actions(Action("Открыть HH",()=>{OpenOriginal("https://hh.ru");return Task.CompletedTask;},true),Action("Резюме и версии",()=>NavigateCore("resumes")),Action("Проверить ChatGPT",()=>NavigateCore("settings")),Action("Отклики",()=>NavigateCore("applications")),Action("Переписка",()=>NavigateCore("inbox"))));Add(pilot);
        var plan=await api.Get("agent/pilot-plan");
        var queue=Card("Очередь пилота",$"Кандидатов: {Num(plan,"total")} · готовы к локальной подготовке: {Num(plan,"ready")} · исключены история/дубли: {Num(plan,"excluded_history_or_drafts")}. Рейтинг по всем активным стратегиям. Данные только из локального импорта.");
        foreach(var item in Rows(plan,"rows"))
        {
            var taskCard=Card(S(item,"title"),$"{S(item,"employer")} · {S(item,"profile")} · {S(item,"decision")} · {Num(item,"fit_score")}/100");
            taskCard.Children.Add(Line($"Зарплата: {S(item,"salary_signal")} · Резюме: {S(item,"resume_family","не выбрано")} · фактов: {Num(item,"evidence_count")}",true));
            var reasons=string.Join("; ",Rows(item,"reasons").Select(x=>x.ToString()));if(reasons.Length>0)taskCard.Children.Add(Line(reasons,true));
            if(S(item,"url","")!="")taskCard.Children.Add(Action("Проверить на HH",()=>{OpenOriginal(S(item,"url"));return Task.CompletedTask;}));
            if(!Bool(item,"blocked"))
            {
                var reviewedCandidate=Check("Проверил вакансию и выбранную локальную версию резюме");taskCard.Children.Add(reviewedCandidate);
                taskCard.Children.Add(Action("Подготовить отклик по RAG",async()=>{if(reviewedCandidate.IsChecked!=true)throw new InvalidOperationException("Подтвердите выбранную вакансию и версию резюме.");var result=await api.Post("agent/pilot-prepare",new{vacancy_id=Num(item,"vacancy_id"),profile_id=Num(item,"profile_id"),resume_version_id=Num(item,"resume_version_id"),confirmed=true});await LoadPage();ShowDialog("Локальный черновик",S(result,"status")=="draft_ready"?S(result,"letter"):S(result,"reason"));},true));
            }
            queue.Children.Add(taskCard);
        }
        AddFolded(queue,"Очередь пилота","Реальные импортированные вакансии и блокеры",true);
        var ask = Card("Диалог с твоим опытом", "Извлекает только подтверждённые факты. Внешнее обращение — только с явным согласием и собственными материалами.");
        var query = Input("", true); var model = Choice([("chatgpt", "ChatGPT — подписка (только мои материалы)"), ("local", "Локальная LLM"), ("rules", "Только факты и правила"), ("cloud", "Облачная LLM — API-ключ")],Bool(chat,"connected")&&Bool(chat,"consent")?"chatgpt":"local"); var consent = Check("В запросе только мои разрешённые собственные материалы (не HH / переписка)");
        Field(ask, "Вопрос к агенту", query); Field(ask, "Режим анализа", model); ask.Children.Add(consent);
        ask.Children.Add(Action("Спросить агента", async () => { var r = await api.Post("agent/ask", new { query = query.Text, provider = Selected(model), own_material = consent.IsChecked == true }); await LoadPage(); ShowDialog("Анализ завершён", S(r?["result"], "summary")); }, true)); Add(ask);
        var work=Card("ChatGPT / Work · интерактивный режим","Используй текущий ChatGPT без API-ключа: подготовь пакет разрешённых фактов, передай его в чат, затем проверь и импортируй JSON-ответ. Не отправляет HH, переписку или закрытые факты.");
        var task=Input("Составь рекомендации по позиционированию моего подтверждённого опыта для руководящей IT-роли.",true);
        var onlyOwn=Check("Вопрос содержит только мои разрешённые собственные материалы");
        var packet=Input("",true);packet.IsReadOnly=true;packet.MaxHeight=180;
        Field(work,"Задача для Work",task);work.Children.Add(onlyOwn);
        work.Children.Add(Action("Сформировать пакет",async()=>{if(onlyOwn.IsChecked!=true)throw new InvalidOperationException("Подтверди собственные материалы.");var p=await api.Post("agent/work/prepare",new{query=task.Text,own_material=true});packet.Text=Json(p);},true));
        Field(work,"Пакет для передачи в чат",packet);
        work.Children.Add(Actions(Action("Копировать пакет",()=>{Copy(packet.Text);return Task.CompletedTask;}),Action("Сохранить задачу для Work",async()=>{if(onlyOwn.IsChecked!=true||string.IsNullOrWhiteSpace(packet.Text))throw new InvalidOperationException("Сформируйте разрешённый пакет.");var file=Path.Combine(api.Root,"data","work-request.json");await File.WriteAllTextAsync(file,packet.Text);ShowDialog("Задача сохранена","В этом чате напиши: «Обработай задачу CareerPilot из work-request.json». Ответ появится в work-response-review.json после работы агента.");},true)));
        var response=Input("",true);response.MaxHeight=220;Field(work,"JSON-ответ агента",response);
        var pending=Path.Combine(api.Root,"data","work-response-review.json");
        if(File.Exists(pending)&&new FileInfo(pending).Length<200000)response.Text=await File.ReadAllTextAsync(pending);
        work.Children.Add(Action("Загрузить JSON-ответ",async()=>{var file=PickFile("JSON|*.json");if(file!=null){if(new FileInfo(file).Length>200000)throw new InvalidOperationException("Файл слишком большой");response.Text=await File.ReadAllTextAsync(file);}}));
        var reviewed=Check("Проверил ответ и разрешаю сохранить его локально");work.Children.Add(reviewed);
        work.Children.Add(Action("Импортировать ответ",async()=>{if(reviewed.IsChecked!=true||onlyOwn.IsChecked!=true)throw new InvalidOperationException("Нужно подтверждение материала и результата.");var p=JsonNode.Parse(response.Text)?.AsObject()??throw new InvalidOperationException("Введите JSON-объект.");p["reviewed"]=true;p["own_material"]=true;await api.Post("agent/work/import",p);await LoadPage();},true));AddFolded(work,"ChatGPT / Work","Интерактивный облачный помощник без API-ключа");
        Heading("Вопросы к тебе");
        var waiting = Rows(questions).Where(q => S(q, "status") != "answered").ToList();
        if (waiting.Count == 0) Add(Card("Нет открытых вопросов", "Запусти анализ вакансии, чтобы обнаружить пробелы в знаниях."));
        foreach (var q in waiting)
        {
            var id = Num(q, "id"); var card = Card(S(q, "question"), $"{S(q, "topic")} · #{id} · {S(q, "status")}"); card.Children.Add(Line(S(q, "reason"), true)); var input = Input("", true); var visibility = Visibility(); var confirm = Check("Подтверждаю точность моего ответа"); Field(card, "Твой ответ", input); Field(card, "Видимость факта", visibility); card.Children.Add(confirm);
            card.Children.Add(Actions(Action("Ответить и сохранить", async () => { if (confirm.IsChecked != true) throw new InvalidOperationException("Подтверди точность ответа."); await Mutate($"agent/questions/{id}/answer", new { answer = input.Text, visibility = Selected(visibility), confirmed = true }); }, true), Action("Отложить", () => Mutate($"agent/questions/{id}/defer")))); AddFolded(card, S(q,"question"), $"{S(q,"topic")} · #{id} · {S(q,"status")}");
        }
        var done = Rows(questions).Where(q => S(q,"status") == "answered").ToList();
        if (done.Count > 0) { var p = Card($"Отвечено: {done.Count}"); p.Children.Add(Details("История", string.Join("\n\n", done.Select(q => $"{S(q,"question")} → факт #{S(q,"answer_fact_id")}")))); Add(p); }
        Heading("Журнал анализа");
        foreach (var r in Rows(runs).Take(20))
        {
            var result = r["result"]; var p = Card($"Анализ #{S(r, "id")} · {S(r,"provider")}", $"{S(r,"created_at")} · {(Bool(r,"stale") ? "Требует переоценки" : "Контекст актуален")} · {S(r,"model")}"); p.Children.Add(Line(S(result,"summary"))); p.Children.Add(Details("Основания и подробности", Json(r)));
            if (Num(r,"vacancy_id") > 0 && Num(r,"profile_id") > 0) p.Children.Add(Action("Переоценить", () => Mutate($"agent/assess/{Num(r,"vacancy_id")}", new { profile_id = Num(r,"profile_id"), provider = "local" })));
            else p.Children.Add(Action("Повторить локально", () => Mutate("agent/ask", new { query = S(r,"query"), provider = "local" }))); Add(p);
        }
    }
    private async Task Vacancies()
    {
        var profiles = await api!.Get("search-profiles");
        var import = Card("Импорт наблюдений", "JSON/CSV из явно выбранных карточек HH. Сервис не посещает сайт. Сначала проверка, затем локальное сохранение.");
        var content = Input("", true); content.MaxHeight = 220;
        Field(import, "Данные JSON или CSV (url,title,employer, …)", content);
        import.Children.Add(Actions(Action("Открыть файл", async () => { var file = PickFile("JSON и CSV|*.json;*.csv"); if (file != null) { if (new FileInfo(file).Length > 2_000_000) throw new InvalidOperationException("Файл слишком большой."); content.Text = await File.ReadAllTextAsync(file); } }), Action("Предпросмотр", async () => { var text = content.Text.Trim(); object payload = text.StartsWith("[") ? new { items = JsonNode.Parse(text), confirm = false } : new { csv_text = text, confirm = false }; intakePreview = await api.Post("agent/intake", payload); await LoadPage(); }, true)));
        if (intakePreview != null) { import.Children.Add(Details("Результат предварительной проверки", Json(intakePreview["rows"]))); import.Children.Add(Action("Подтвердить импорт в базу", async () => { await api.Post("agent/intake", new { items = intakePreview["items"], confirm = true }); intakePreview = null; await LoadPage(); }, true)); } AddFolded(import, "Импорт вакансий", "JSON / CSV · предпросмотр и сохранение", intakePreview != null);
        var single=Card("Добавить одну вакансию","Вставьте данные из видимой карточки. Ссылка не загружается автоматически.");
var url=Input();var vacancyTitle=Input();var employer=Input();var description=Input("",true);var format=Choice([("unknown","Не указан"),("remote","Удалённо"),("onsite","Не удалённо")]);var salaryChoice=Choice([("unknown","Не проверена"),("missing","Не указана"),("published","Указана")]);var salaryText=Input();var netMin=Input();var netMax=Input();var own=Check("Подтверждаю, что данные взяты из открытой карточки");
        Field(single,"Ссылка HH",url);Field(single,"Должность",vacancyTitle);Field(single,"Работодатель",employer);Field(single,"Формат",format);Field(single,"Зарплата",salaryChoice);Field(single,"Текст зарплаты (без перевода gross в net)",salaryText);Field(single,"Минимум ₽ net / месяц — только если явно указан",netMin);Field(single,"Максимум ₽ net / месяц — только если явно указан",netMax);Field(single,"Описание",description);single.Children.Add(own);
        single.Children.Add(Action("Сохранить локально",async()=>{if(own.IsChecked!=true)throw new InvalidOperationException("Подтвердите наблюдение.");await api.Post("agent/intake",new{items=new[]{new{url=url.Text,title=vacancyTitle.Text,employer=employer.Text,format=Selected(format),salary_visibility=Selected(salaryChoice),salary_text=salaryText.Text,salary_from_net=string.IsNullOrWhiteSpace(netMin.Text)?(int?)null:int.Parse(netMin.Text),salary_to_net=string.IsNullOrWhiteSpace(netMax.Text)?(int?)null:int.Parse(netMax.Text),description=description.Text}},confirm=true});await LoadPage();},true));AddFolded(single,"Быстрый импорт одной вакансии","Без JSON и без автоматического посещения сайта");
        var sort = Card("Приоритеты", "Детерминированная оценка всех сохранённых реальных вакансий по выбранной стратегии."); var profile = ProfilesChoice(profiles); Field(sort, "Стратегия", profile);
        sort.Children.Add(Action("Ранжировать вакансии", async () => { triageResult = await api.Post("agent/triage", new { profile_id = SelectedId(profile) }); await LoadPage(); }, true)); Add(sort);
        if (triageResult != null)
        {
            Heading("Результаты приоритетов");
            foreach (var v in Rows(triageResult, "rows"))
            {
                var p = Card(S(v,"title"), $"{S(v,"employer")} · {S(v,"decision")} · приоритет {S(v,"priority_score")} / 100");
                p.Children.Add(Line($"Стратегия: {S(v,"fit_score")}% · лексическое покрытие опытом: {S(v,"evidence_coverage")}% · фактов: {S(v,"evidence_count")}",true));
                p.Children.Add(Line($"Зарплата: {S(v,"salary_signal")} · {(Bool(v,"prior_application") ? "Отклик уже был — не повторять" : "Локальная оценка")}" ));
                if(v["recommendation"] is JsonObject recommended)p.Children.Add(Line($"Подходящее семейство резюме: {S(recommended,"family")} · {(Bool(recommended,"approved_version_available")?"версия утверждена":"нужно утвердить версию")}",true));
                p.Children.Add(Details("Пояснение рейтинга и основания",Json(v)));
                p.Children.Add(Action("AI-анализ", async () => { await api.Post($"agent/assess/{Num(v,"vacancy_id")}", new { profile_id = Num(triageResult,"profile_id"), provider = "local" }); current = "agent"; await LoadPage(); }, true)); Add(p);
            }
        }
        var search = Card("Каталог вакансий"); var q = Input(vacancyQuery); var favorites = Check("Только избранное", favoritesOnly); Field(search,"Поиск по названию, работодателю и описанию",q); search.Children.Add(favorites); search.Children.Add(Action("Найти", async () => { vacancyQuery = q.Text; favoritesOnly = favorites.IsChecked == true; await LoadPage(); })); Add(search);
        var rows = await api.Get($"vacancies?limit=100&q={Uri.EscapeDataString(vacancyQuery)}&favorites_only={favoritesOnly.ToString().ToLowerInvariant()}");
        foreach (var v in Rows(rows).Where(v => S(v,"provenance") != "DEMO"))
        {
            var id = Num(v,"id"); var p = Card(S(v,"title"), $"{S(v,"employer")}  ·  {S(v,"area")}  ·  {S(v,"provenance")}"); var salary = Text(Money(v), 20, bold: true); salary.Foreground = Brush("#83B9FF"); p.Children.Add(salary); p.Children.Add(Line(Bool(v,"remote") ? "Удалённая работа" : Bool(v,"remote_known") ? "Не удалённо" : "Формат не подтверждён", true)); p.Children.Add(Details("Описание и источник", S(v,"description")));
            var strategy = ProfilesChoice(profiles); Field(p,"Стратегия анализа",strategy); var actions = Actions(Action(Bool(v,"favorite") ? "Убрать из избранного" : "В избранное", async () => { if (Bool(v,"favorite")) await api.Delete($"favorites/{id}"); else await api.Post($"favorites/{id}"); await LoadPage(); }), Action("AI-анализ", async () => { await api.Post($"agent/assess/{id}", new { profile_id=SelectedId(strategy), provider="local" }); current = "agent"; await LoadPage(); }, true));
            if (long.TryParse(S(v,"external_id"), out var external)) actions.Children.Add(Action("Открыть оригинал", () => { OpenOriginal($"https://hh.ru/vacancy/{external}"); return Task.CompletedTask; })); p.Children.Add(actions); Add(p);
        }
        if (!Rows(rows).Any(v => S(v,"provenance") != "DEMO")) Add(Card("Нет подходящих вакансий", "Импортируй реальные наблюдения или измени фильтр."));
    }
    private async Task Profiles()
    {
        var rows = await api!.Get("search-profiles");
        foreach (var r in Rows(rows).Cast<JsonNode?>().Append(null))
        {
            var p = Card(r == null ? "Новый поисковый профиль" : S(r,"name")); var name = Input(S(r,"name","")); var query = Input(S(r,"query","")); var keys = Input(string.Join(", ",Rows(r,"keywords").Select(x=>x.ToString()))); var negatives = Input(string.Join(", ",Rows(r,"negative_terms").Select(x=>x.ToString()))); var min = Input(S(r,"salary_net_min","0")); var target = Input(S(r,"salary_net_target","0")); var threshold = Input(S(r,"missing_salary_fit","75")); var remote = Check("Только удалёнка",r!=null&&Bool(r,"remote_required")); var enabled = Check("Активен",r==null||Bool(r,"enabled"));
            Field(p,"Название",name); Field(p,"Поисковый запрос",query); Field(p,"Ключевые слова (через запятую)",keys); Field(p,"Исключить слова",negatives); Field(p,"Минимум net",min); Field(p,"Целевая зарплата net",target); Field(p,"Порог неизвестной зарплаты (0–100)",threshold); p.Children.Add(remote); p.Children.Add(enabled);
            object Body() => new { name=name.Text, query=query.Text, keywords=Split(keys.Text), negative_terms=Split(negatives.Text), salary_net_min=int.Parse(min.Text), salary_net_target=int.Parse(target.Text), missing_salary_fit=int.Parse(threshold.Text),remote_required=remote.IsChecked==true,enabled=enabled.IsChecked==true};
            var actions=Actions(Action(r==null?"Создать":"Сохранить",async()=>{ if(r==null)await api.Post("search-profiles",Body());else await api.Patch($"search-profiles/{Num(r,"id")}",Body());await LoadPage();},true));
            if(r!=null) actions.Children.Add(Action("Локальный пересчёт",async()=>{await api.Post("search-runs",new{profile_id=Num(r,"id"),mode="hh_ui"}); ShowDialog("Пересчёт выполнен","Результаты доступны в разделе Вакансии.");})); p.Children.Add(actions); AddFolded(p, r == null ? "Создать поисковый профиль" : S(r,"name"), r == null ? "Настрой параметры и критерии поиска" : $"Цель: {S(r,"salary_net_target")} ₽ · {(Bool(r,"enabled") ? "Активен" : "Отключён")}");
        }
    }
    private static string[] Split(string s) => s.Split(',',StringSplitOptions.TrimEntries|StringSplitOptions.RemoveEmptyEntries);
}
