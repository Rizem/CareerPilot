using System.IO;
using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Media;
using Ellipse = System.Windows.Shapes.Ellipse;
using System.Windows.Automation;
using Microsoft.Win32;

namespace CareerPilot.Desktop;

public partial class MainWindow
{
    // Presentation data and confirmed history are held in separate variables.
    private bool analyticsDemo = true;
    private int analyticsPeriod = 30;
    private int analyticsLoadedPeriod;
    private JsonNode? analyticsRealReport;
    private JsonNode? analyticsRealAdvice;
    private bool analyticsLoading;
    private static readonly System.Globalization.CultureInfo Ru = System.Globalization.CultureInfo.GetCultureInfo("ru-RU");
    private static string Percent(int n,int total) => total==0 ? "—" : (100.0*n/total).ToString("0.#",Ru)+"%";
    private static string Salary(int n) => n>0 ? n.ToString("N0",Ru)+" ₽" : "—";
    private static bool Reached(JsonNode r,string kind) => Rows(r,"milestones").Any(x=>x.ToString()==kind);

    private Task Analytics()
    {
        RenderAnalyticsPage();
        return Task.CompletedTask;
    }

    internal static void SetAnalyticsSourceIndicator(Ellipse indicator,bool demo,bool real,string description)
    {
        indicator.Fill=Brush(demo?"#FFD166":real?"#65DCAA":"#728196");
        indicator.ToolTip=description;
        AutomationProperties.SetName(indicator,description);
    }

    internal void RenderAnalyticsPage()
    {
        Page.Children.Clear();
        var toolbar=new WrapPanel {Margin=new Thickness(0,0,0,13)};
        var period=Choice([("7","7 дней"),("30","30 дней"),("90","90 дней"),("365","Год")],analyticsPeriod.ToString());
        period.MinWidth=132;period.Margin=new Thickness(0,0,10,0);
        var refresh=new Button{Content="Обновить отчёт",Style=(Style)FindResource("AccentButton"),Margin=new Thickness(0,0,8,0)};
        var demo=new Button{Content="Демо",Margin=new Thickness(0,0,8,0)};
        var csv=new Button{Content="CSV",Margin=new Thickness(0,0,8,0)};
        var json=new Button{Content="JSON"};
        var status=new Ellipse{Width=10,Height=10,VerticalAlignment=VerticalAlignment.Center,Margin=new Thickness(0,0,12,0)};
        SetAnalyticsSourceIndicator(status,analyticsDemo,!analyticsLoading&&analyticsRealReport!=null&&analyticsLoadedPeriod==analyticsPeriod,
            analyticsDemo?"Демонстрационные данные" :
            analyticsLoading?"Загрузка подтверждённого отчёта…" :
            analyticsRealReport==null?"Реальный отчёт ещё не получен":
            analyticsLoadedPeriod!=analyticsPeriod?"Период изменён · обновите отчёт":
            "Реальные данные · подтверждённая локальная история");
        foreach(var control in new UIElement[]{status,period,refresh,demo,csv,json})toolbar.Children.Add(control);
        Page.Children.Add(toolbar);
        var body=new StackPanel();Page.Children.Add(body);
        void RenderReport()
        {
            body.Children.Clear();
            csv.IsEnabled=json.IsEnabled=!analyticsDemo&&analyticsRealReport!=null&&analyticsPeriod==analyticsLoadedPeriod&&!analyticsLoading;
            if(analyticsDemo)RenderBi(body,DemoAnalytics.Build(analyticsPeriod),true,null);
            else if(analyticsRealReport is not null&&analyticsLoadedPeriod==analyticsPeriod)RenderBi(body,analyticsRealReport,false,analyticsRealAdvice);
            else body.Children.Add(Frame(Card("Отчёт не загружен","Нажмите «Обновить отчёт» для чтения подтверждённых данных из локальной базы.")));
        }
        period.SelectionChanged+=(_,_)=>{
            if(analyticsLoading)return;
            analyticsPeriod=int.Parse(Selected(period));
            RenderAnalyticsPage();
        };
        demo.Click+=(_,_)=>{if(!analyticsLoading){analyticsDemo=true;RenderAnalyticsPage();}};
        refresh.Click+=async(_,_)=>{
            if(analyticsLoading)return;
            analyticsDemo=false;analyticsLoading=true;
            analyticsRealReport=null;analyticsRealAdvice=null;
            refresh.IsEnabled=demo.IsEnabled=period.IsEnabled=csv.IsEnabled=json.IsEnabled=false;
            SetAnalyticsSourceIndicator(status,false,false,"Загрузка подтверждённого отчёта…");
            body.Children.Clear();
            var requestPeriod=analyticsPeriod;
            try
            {
                if(api is null)throw new InvalidOperationException("Локальное ядро не подключено.");
                var result=await api.Get($"analytics/overview?days={requestPeriod}&provider=hh");
                if(result is null)throw new InvalidOperationException("Пустой ответ ядра.");
                analyticsRealReport=result;analyticsLoadedPeriod=requestPeriod;
                try { analyticsRealAdvice=await api.Get("optimization/recommendations"); } catch { analyticsRealAdvice=null; }
                analyticsLoading=false;
                // The user may have navigated to another section while awaiting the API.
                if(current=="analytics")RenderAnalyticsPage();
            }
            catch(Exception ex)
            {
                analyticsLoading=false;refresh.IsEnabled=demo.IsEnabled=period.IsEnabled=true;
                SetAnalyticsSourceIndicator(status,false,false,"Реальный отчёт недоступен · демо не подставлены");
                body.Children.Add(Frame(Card("Не удалось получить отчёт",ex.Message)));
            }
        };
        async Task Export(string format)
        {
            if(analyticsDemo||analyticsLoading||analyticsRealReport==null||analyticsLoadedPeriod!=analyticsPeriod||api==null)return;
            var picker=new SaveFileDialog{FileName=$"careerpilot-analytics.{format}",AddExtension=true,OverwritePrompt=true};
            if(picker.ShowDialog(this)!=true)return;
            try{await File.WriteAllBytesAsync(picker.FileName,await api.Download($"analytics/export?days={analyticsLoadedPeriod}&provider=hh&fmt={format}"));}
            catch(Exception ex){MessageBox.Show(this,ex.Message,"Экспорт");}
        }
        csv.Click+=async(_,_)=>await Export("csv");json.Click+=async(_,_)=>await Export("json");
        RenderReport();
    }

    internal static void RenderBi(StackPanel body,JsonNode report,bool synthetic,JsonNode? advice)
    {
        var overview=report["overview"];var m=overview?["milestones"];var rows=Rows(report,"records").ToArray();
        int n=Num(overview,"applications_submitted"),inv=Num(m,"invitation"),interviews=Num(m,"interview_completed"),offers=Num(m,"offer"),viewed=Num(m,"viewed");
        int responses=rows.Count(r=>Reached(r,"invitation")||Reached(r,"rejection")||Reached(r,"offer"));
        var offerRows=rows.Where(r=>Reached(r,"offer")).ToArray();
        var offerSalaries=offerRows.Select(r=>Num(r,"confirmed_salary_net")).Where(s=>s>0).Order().ToArray();
        int median=offerSalaries.Length==0?0:(int)(((long)offerSalaries[(offerSalaries.Length-1)/2]+offerSalaries[offerSalaries.Length/2])/2);
        int target=offerSalaries.Count(s=>s>=200000);
        var kpis=new UniformGrid{Columns=3,Margin=new Thickness(-7,0,-7,10)};
        foreach(var (title,value,sub,accent) in new[]{
            ("Отклики",n.ToString(),"За выбранный период","#83B9FF"),
            ("Просмотры",viewed.ToString(),Percent(viewed,n)+" от отправленных","#83B9FF"),
            ("Приглашения",inv.ToString(),Percent(inv,n)+" конверсия","#83B9FF"),
            ("Ответ работодателя",Percent(responses,n),responses+" уникальных откликов","#B3ACFF"),
            ("Собеседования",interviews.ToString(),Percent(interviews,inv)+" от приглашений","#B3ACFF"),
            ("Офферы",offers.ToString(),Percent(offers,n)+" от откликов","#81E7BB")})
        {
            var k=Card(title);var number=Text(value,30,bold:true);number.Foreground=Brush(accent);k.Children.Add(number);k.Children.Add(Text(sub,12,true));
            var tile=Frame(k);tile.Margin=new Thickness(7,0,7,12);tile.Padding=new Thickness(16);kpis.Children.Add(tile);
        }
        body.Children.Add(kpis);
        if(!synthetic)
        {
            var observed=Rows(report,"hh_ui_history").ToArray();
            var info=Card("Наблюдения из HH","Последний импорт видимых статусов, не подтверждённая воронка; период событий неизвестен.");
            var stats=report["hh_ui_history_states"];
            info.Children.Add(Line($"Всего: {observed.Length} · собеседования: {Num(stats,"interview")} · отказы: {Num(stats,"rejection")} · ожидание: {Num(stats,"viewed")+Num(stats,"not_viewed")+Num(stats,"waiting")}"));
            foreach(var r in Rows(report["hh_ui_profile_snapshot"],"resumes"))info.Children.Add(Line($"{S(r,"title")} · просмотры: {S(r,"views")} · приглашения: {S(r,"invitations")}",true));
            info.Children.Add(Details("Записи HH",Json(report["hh_ui_history"])));body.Children.Add(Frame(info));
        }
        var trends=Card("Динамика поиска","Когорты по дате отправки · приглашения относятся к этим же откликам");
        var days=Math.Clamp(Num(report,"days"),1,3650);
        int bucket=days<=7?1:days<=90?7:30;
        int count=(days+bucket-1)/bucket;
        var intervals=Enumerable.Range(0,count).Reverse().Select(i=>{
            var cohort=rows.Where(r=>Num(r,"age_days")/bucket==i).ToArray();
            return new BiPoint(i==0?"Сейчас":$"−{i*bucket} д",cohort.Length,cohort.Count(r=>Reached(r,"invitation")));
        }).ToArray();
        trends.Children.Add(new BiTrendChart(intervals){Height=230,Margin=new Thickness(0,4,0,0)});
        var legend=new WrapPanel();
        foreach(var (label,color) in new[]{("● Отклики","#72B6FF"),("● Приглашения","#B1A0FA"),("Наведите курсор на точку","#B3C1D2")})
        {var t=Text(label,12);t.Foreground=Brush(color);t.Margin=new Thickness(0,0,18,0);legend.Children.Add(t);}
        trends.Children.Add(legend);
        body.Children.Add(Frame(trends));
        var split=new Grid();split.ColumnDefinitions.Add(new ColumnDefinition());split.ColumnDefinitions.Add(new ColumnDefinition());
        var funnel=Card("Конверсионная воронка","Уникальные отклики, достигшие этапов");
        foreach(var (label,value,col) in new[]{("Отправлено",n,"#6AABFF"),("Просмотрено",viewed,"#6AABFF"),("Приглашения",inv,"#9C9BF5"),("Собеседования",interviews,"#9C9BF5"),("Офферы",offers,"#65DCAA")})
        {
            var line=new Grid{Margin=new Thickness(0,10,0,4)};line.Children.Add(Text(label,13));
            var v=Text($"{value} · {Percent(value,n)}",13,bold:true);v.HorizontalAlignment=HorizontalAlignment.Right;line.Children.Add(v);funnel.Children.Add(line);
            funnel.Children.Add(new ProgressBar{Style=(Style)Application.Current.FindResource("KnowledgeProgress"),Minimum=0,Maximum=Math.Max(1,n),Value=Math.Min(Math.Max(1,n),value),Height=9,Foreground=Brush(col)});
        }
        var f=Frame(funnel);f.Margin=new Thickness(0,0,8,16);split.Children.Add(f);
        string State(JsonNode r)
        {
            // Real reports supply a current state; demo outcomes are derived only from milestones.
            var state=S(r,"state","");
            if(state=="accepted"||state=="offer")return "Оффер";
            if(state=="rejection")return "Отказ";
            if(state=="invitation")return "В работе";
            if(state=="pending")return "Ожидание";
            return Reached(r,"offer")?"Оффер":Reached(r,"rejection")?"Отказ":Reached(r,"invitation")?"В работе":"Ожидание";
        }
        var states=new[]{"Оффер","В работе","Отказ","Ожидание"}.Select((label,i)=>new BiSlice(label,rows.Count(r=>State(r)==label),new[]{"#65DCAA","#76B1FF","#E0879A","#62738B"}[i])).ToArray();
        var mix=Card("Текущие статусы","Каждый отклик учитывается один раз");
        mix.Children.Add(new BiDonutChart(states){Height=200});
        var leg=new WrapPanel{Margin=new Thickness(0,5,0,0)};
        foreach(var s in states){var t=Text($"● {s.Label}  {s.Value}",12);t.Foreground=Brush(s.Color);t.Margin=new Thickness(0,0,13,5);leg.Children.Add(t);}mix.Children.Add(leg);
        var g=Frame(mix);g.Margin=new Thickness(8,0,0,16);Grid.SetColumn(g,1);split.Children.Add(g);body.Children.Add(split);
        var pay=Card("Зарплатная аналитика",synthetic?"Предложения · net / месяц":"Только подтверждённые суммы по предложениям · net / месяц");
        var payGrid=new UniformGrid{Columns=3};
        foreach(var (label,value) in new[]{("Лучшее предложение",Salary(offerSalaries.LastOrDefault())),("Медиана",Salary(median)),("Достигли 200 тыс. ₽",target+" из "+offers)})
        {
            var p=Card(label);var t=Text(value,24,bold:true);t.Foreground=Brush("#81E7BB");p.Children.Add(t);var box=Frame(p);box.Margin=new Thickness(0,0,8,12);box.Padding=new Thickness(13);payGrid.Children.Add(box);
        }
        pay.Children.Add(payGrid);
        pay.Children.Add(Text($"Сумма подтверждена: {offerSalaries.Length} из {offers}. Неизвестные суммы не заменяются прогнозами.",12,true));
        var known=rows.Count(r=>Num(r,"confirmed_salary_net")>0);
        pay.Children.Add(Line($"Офферы от 200 тыс. ₽: {target} из {offers}   ·   Подтверждённых сумм среди всех откликов: {known} из {n}",true));
        foreach(var offer in offerRows.OrderByDescending(r=>Num(r,"confirmed_salary_net")).Take(12))
        {
            var line=new Grid{Margin=new Thickness(0,9,0,0)};line.ColumnDefinitions.Add(new ColumnDefinition());line.ColumnDefinitions.Add(new ColumnDefinition{Width=GridLength.Auto});
            var info=Text(synthetic?$"{S(offer,"offer_role")}  ·  {S(offer,"employer")}":$"Отклик #{S(offer,"application_id")} · подтверждённое предложение",13);
            line.Children.Add(info);var amount=Text(Salary(Num(offer,"confirmed_salary_net")),16,bold:true);amount.Foreground=Brush("#81E7BB");Grid.SetColumn(amount,1);line.Children.Add(amount);pay.Children.Add(line);
        }
        body.Children.Add(Frame(pay));
        var table=Card("Эффективность резюме и стратегий","Сравнивайте показатели на одинаковом горизонте");
        if(report["segments"] is JsonObject segments)
        {
            foreach(var pair in segments.Where(p=>synthetic||p.Key.StartsWith("resume:")||p.Key.StartsWith("strategy:")))
            {
                int total=Num(pair.Value,"applications_submitted"),i=Num(pair.Value?["milestones"],"invitation"),o=Num(pair.Value?["milestones"],"offer");
                var r=Card(pair.Key,$"{total} откликов   ·   {i} приглашений   ·   {o} офферов   ·   {Percent(i,total)}");
                r.Children.Add(new ProgressBar{Style=(Style)Application.Current.FindResource("KnowledgeProgress"),Minimum=0,Maximum=Math.Max(1,total),Value=Math.Min(Math.Max(1,total),i),Height=7,Foreground=Brush("#83B9FF")});
                var card=Frame(r);card.Margin=new Thickness(0,0,0,8);card.Padding=new Thickness(12);table.Children.Add(card);
            }
        }
        body.Children.Add(Frame(table));
        var quality=Card(synthetic?"Интерпретация сценария":"Рекомендации и качество данных");
        if(synthetic){quality.Children.Add(Line($"{target} условных предложения достигают порога 200 тыс. ₽ net."));quality.Children.Add(Line("Сравнивайте конверсии по одинаковым периодам; малая выборка не доказывает превосходство стратегии.",true));}
        else
        {
            quality.Children.Add(Line($"Подтверждённых откликов с известным зарплатным соответствием: {Num(overview,"salary_qualification_known")} из {n}.",true));
            var qualified=overview?["qualified_opportunity_rate_lower_bound"];
            quality.Children.Add(Line($"Квалифицированные возможности (нижняя граница): {Percent(Num(qualified,"numerator"),Num(qualified,"denominator"))}."));
            quality.Children.Add(Line($"Принятых предложений: {Num(m,"accepted")}; отклонений: {Num(m,"rejection")}.",true));
            foreach(var a in Rows(advice,"suggestions"))quality.Children.Add(Line(a.ToString()));
            if(advice is null)quality.Children.Add(Line("Рекомендации не загружены.",true));
            quality.Children.Add(Details("Подробные записи",Json(report["records"])));
            quality.Children.Add(Details("Отдельные наблюдения HH",Json(report["hh_ui_profile_snapshot"])));
        }
        quality.Children.Add(Line(S(report,"methodology"),true));body.Children.Add(Frame(quality));
    }
}
