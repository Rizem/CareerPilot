using System.Globalization;
using System.Diagnostics;
using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;

namespace CareerPilot.Desktop;

public partial class MainWindow
{
    private async Task Jobs()
    {
        var jobs=await api!.Get("jobs");var profiles=await api.Get("search-profiles");var p=Card("Локальные задачи",Bool(jobs,"scheduler_available")?"Планировщик доступен.":"Планировщик недоступен.");var kind=Choice([("backup","Резервная копия"),("hh_ui_search","Пересчёт локальных HH-наблюдений"),("demo_search","DEMO-поиск")]);var profile=ProfilesChoice(profiles);var interval=Input("60");Field(p,"Тип задачи",kind);Field(p,"Стратегия (для пересчёта)",profile);Field(p,"Интервал, минут",interval);p.Children.Add(Actions(Action("Создать локальную задачу",()=>Mutate("jobs",new{kind=Selected(kind),interval_minutes=int.Parse(interval.Text),profile_id=Selected(kind)=="backup"?(int?)null:SelectedId(profile),enabled=true}),true),Action("Сделать резервную копию",async()=>{var result=await api.Post("backup");ShowDialog("Резервная копия",$"{S(result,"file")} · целостность: {S(result,"verified")}");})));Add(p);
        foreach(var j in Rows(jobs,"jobs")){var id=Num(j,"id");var card=Card($"#{id} · {S(j,"kind")}",$"{S(j,"status")} · запуск: {S(j,"next_run_at")} · интервал: {S(j,"interval_minutes")} мин");card.Children.Add(Line(S(j,"last_result"),true));if(Bool(j,"enabled"))card.Children.Add(Actions(Action("Запустить сейчас",()=>Mutate($"jobs/{id}/run-now")),Action("Отключить",()=>Mutate($"jobs/{id}/disable"))));Add(card);}
    }
    private async Task Settings()
    {
        var llm=await api!.Get("integrations/llm/status");var consent=await api.Get("agent/mcp-consent");
        var look=Card("Внешний вид", "Acrylic — размытие заднего плана, Mica — приглушённый материал рабочего стола. При недоступности эффектов используется сплошной тёмный фон.");
        look.Children.Add(Actions(Action("Acrylic",()=>{ApplyMaterial(true);return Task.CompletedTask;},true),Action("Mica",()=>{ApplyMaterial(false);return Task.CompletedTask;}),Action("Сплошной фон",()=>{ApplySolidMaterial();return Task.CompletedTask;}),Action("Пример диалога",()=>{ShowDialog("Подтверждение", "Это системный диалог CareerPilot с материалом Desktop Acrylic на поддерживаемой версии Windows 11.");return Task.CompletedTask;})));
        look.Children.Add(BuildAppearanceControls(false)); Add(look);
        var chat=await api.Get("integrations/chatgpt/status");
        var cg=Card("ChatGPT · подписка",$"{ChatGPTStateLabel(chat)} · {S(chat,"email")} · модель: {S(chat,"model")}");
        cg.Children.Add(Line($"Последняя успешная проверка: {ChatGPTCheckedAt(chat)} · истечение текущей сессии: {ChatGPTCheckedAt(chat,"expires_at")}",true));
        var inference=chat?["last_inference"];
        if(S(inference,"state")=="limited")cg.Children.Add(Line("Последний запрос получил ограничение ChatGPT. Проверь лимит тарифа или приложения в ChatGPT; время сброса неизвестно."));
        else if(S(inference,"state","")!="")cg.Children.Add(Line($"Последний запрос: {(S(inference,"state")=="ok"?"успешно":"ошибка")} · {ChatGPTCheckedAt(inference,"checked_at")}",true));
        var budget=chat?["local_budget"];
        if(budget is not null)
        {
            cg.Children.Add(Line("Бюджет CareerPilot — не квота подписки. Расчёт по UTC; включает резерв неизвестных расходов."));
            foreach(var (key,label) in new[]{("daily","Сегодня"),("monthly","Этот месяц")})
            {
                var period=budget[key];var limit=Num(period,"limit");var used=Num(period,"counted");
                cg.Children.Add(Line($"{label}: {used:N0} / {limit:N0} токенов бюджета · остаток {Num(period,"remaining"):N0}"));
                cg.Children.Add(new ProgressBar{Minimum=0,Maximum=Math.Max(1,limit),Value=Math.Min(Math.Max(1,limit),used),Height=7,Margin=new Thickness(0,3,0,4)});
                cg.Children.Add(Line($"Подтверждённые токены: {Num(period,"actual_tokens"):N0} · запросов: {Num(period,"requests")} · с расчётным резервом: {Num(period,"estimated_requests")}",true));
            }
        }
        cg.Children.Add(Line("Остаток общей подписки, недельный лимит приложения и время сброса доступны в настройках ChatGPT, не через текущий API.",true));
        if(S(chat,"last_error","")!="")cg.Children.Add(Line(S(chat,"last_error"),true));
        var diagnostic=chat?["authorization_diagnostic"];
        if(S(diagnostic,"stage","")!="")cg.Children.Add(Line($"Авторизация: {S(diagnostic,"message")} · {ChatGPTCheckedAt(diagnostic,"checked_at")}",true));
        if(Bool(chat,"pending"))cg.Children.Add(Line("Ожидается завершение входа в браузере. Не закрывайте CareerPilot до возврата на локальный callback.",true));
        var accounts=Choice(Rows(chat,"profiles").Select(x=>(S(x,"id"),S(x,"email"))).Prepend(("","Новое подключение")),S(chat,"retry_profile_id",""));
        Field(cg,"Аккаунт / подключение",accounts);
        cg.Children.Add(Actions(Action("Continue with ChatGPT",async()=>{var id=Selected(accounts);var r=await api.Post("integrations/chatgpt/authorize",new{profile_id=string.IsNullOrEmpty(id)?null:id});if(!Uri.TryCreate(S(r,"url"),UriKind.Absolute,out var url)||url.Scheme!="https"||url.Host!="auth.openai.com"||url.AbsolutePath!="/api/accounts/authorize"||url.UserInfo.Length!=0||!url.IsDefaultPort)throw new InvalidOperationException("Некорректный адрес авторизации.");Process.Start(new ProcessStartInfo(url.AbsoluteUri){UseShellExecute=true});},true),Action("Обновить статус",()=>LoadPage())));
        if(Bool(chat,"connected"))
        {
            cg.Children.Add(Action("Проверить соединение и модели (без генерации)",async()=>{await api.Post("integrations/chatgpt/models");await LoadPage();}));
            if(Rows(chat,"models").Any())
            {
                var chatModel=Choice(Rows(chat,"models").Select(x=>(S(x,"slug"),S(x,"display_name"))),S(chat,"model"));
                var cgConsent=Check("Разрешаю обработку моих публичных собственных материалов в ChatGPT (не HH, переписка или NDA)",Bool(chat,"consent"));
                var daily=Input(S(chat,"daily_token_budget","100000"));var monthly=Input(S(chat,"monthly_token_budget","1000000"));
                Field(cg,"Модель",chatModel);Field(cg,"Локальный бюджет токенов в день",daily);Field(cg,"Локальный бюджет токенов в месяц",monthly);cg.Children.Add(cgConsent);
                cg.Children.Add(Actions(Action("Сохранить настройки",()=>Mutate("integrations/chatgpt/config",new{model=Selected(chatModel),consent=cgConsent.IsChecked==true,daily_token_budget=int.Parse(daily.Text),monthly_token_budget=int.Parse(monthly.Text)}),true),Action("Тест модели (расходует лимит)",async()=>{var r=await api.Post("integrations/chatgpt/test");await LoadPage();ShowDialog("ChatGPT",Json(r));})));
            }
        }
        if(Bool(chat,"signed_in"))cg.Children.Add(Action("Отключить ChatGPT",async()=>{var r=await api.Post("integrations/chatgpt/disconnect");await LoadPage();if(!Bool(r,"revocation_confirmed"))ShowDialog("Отключено локально","Удалённое отключение не подтверждено. Проверьте подключение в настройках ChatGPT.");}));
        cg.Children.Add(Action("Управление лимитами ChatGPT",()=>{Process.Start(new ProcessStartInfo("https://chatgpt.com/settings/usage"){UseShellExecute=true});return Task.CompletedTask;}));Add(cg);
        var mcp=Card("Work / Codex · MCP", "Внешний агент не заменяет локальную LLM автоматически. Доступ к публичным подтверждённым собственным фактам — только с отдельным разрешением. HH и NDA не выдаются.");var allow=Check("Разрешить клиенту MCP получать мои публичные подтверждённые факты",Bool(consent,"public_facts_enabled"));mcp.Children.Add(allow);mcp.Children.Add(Action("Сохранить разрешение",()=>Mutate("agent/mcp-consent",new{public_facts_enabled=allow.IsChecked==true}),true));mcp.Children.Add(Line($"Локальный stdio: {api.Root}\\Start_MCP.cmd",true));Add(mcp);
        foreach(var cloud in new[]{false,true})
        {
            var state=llm?[cloud?"cloud":"local_llm"];var p=Card(cloud?"Облачная LLM":"Локальная LLM",Bool(state,"configured")?$"Настроена: {S(state,"model")}":"Не настроена");var model=Input(S(state,"model",cloud?"":"qwen3.5:9b"));var url=Input(cloud?"":"http://127.0.0.1:11434/v1");var secret=new PasswordBox{Margin=new Thickness(0,3,0,9),Padding=new Thickness(8),MinHeight=34};var tokens=Input("4096");var materialConsent=Check("Разрешаю запросы только с собственными разрешёнными публичными материалами",Bool(state,"consent"));Field(p,"Модель",model);Field(p,"Base URL",url);Field(p,"API-ключ (не отображается и хранится DPAPI)",secret);Field(p,"Максимум output tokens",tokens);if(cloud)p.Children.Add(materialConsent);
            p.Children.Add(Actions(Action("Сохранить конфигурацию",async()=>{await api.Post("integrations/llm/config",new{model=model.Text,base_url=url.Text,api_key=secret.Password,cloud,consent=cloud&&materialConsent.IsChecked==true,max_output_tokens=int.Parse(tokens.Text),max_input_chars=12000});await LoadPage();},true),Action("Тест на нейтральном тексте",async()=>{var result=await api.Post("integrations/llm/test",new{cloud,text="Локальный тест CareerPilot. Сообщи, что тест выполнен."});ShowDialog("Результат",Json(result));})));Add(p);
        }
        var hh=Card("HeadHunter · источники", "Реальные внешние записи отключены. Доступ к обычному сайту — только через явно открываемые страницы.");hh.Children.Add(Details("Статус существующей интеграции",Json(await api.Get("integrations/hh/status"))));hh.Children.Add(Details("Capabilities",Json(await api.Get("capabilities"))));Add(hh);
    }
    private async Task Audit()
    {
        var rows=await api!.Get("audit?limit=100");var p=Card("Журнал операций", "Последние 100 локальных событий.");foreach(var r in Rows(rows)){var title=Text($"{S(r,"action")}  ·  {S(r,"decision")}",14,bold:true);p.Children.Add(title);p.Children.Add(Line($"{S(r,"created_at")}  |  {S(r,"reason")}",true));p.Children.Add(new Separator{Margin=new Thickness(0,7,0,7)});}Add(p);var models=Card("Запросы моделей");foreach(var r in Rows(await api.Get("model-runs")))models.Children.Add(Details($"#{S(r,"id")} · {S(r,"provider")} · {S(r,"model")} · {S(r,"status")}",Json(r)));Add(models);
    }
}
