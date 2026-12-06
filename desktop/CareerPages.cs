using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;

namespace CareerPilot.Desktop;

public partial class MainWindow
{
    private async Task Facts()
    {
        var docs = await api!.Get("profile-documents"); var facts = await api.Get("career-facts");
        var p = Card("Источники знаний", "Документы хранятся локально. Факты подтверждаются отдельно.");
        p.Children.Add(Action("Импортировать документ", async () => { var file = PickFile("Документы|*.txt;*.md;*.docx;*.pdf"); if(file!=null){await api.Upload("resumes/import",file);await LoadPage();} },true));
        foreach(var d in Rows(docs))p.Children.Add(Details(S(d,"name"),S(d,"text"))); Add(p);
        Heading("Карьерные факты");
        foreach (var f in Rows(facts).Cast<JsonNode?>().Append(null))
        {
            var id=Num(f,"id"); var card=Card(f==null?"Добавить факт":$"#{id} · {S(f,"kind")}",f==null?"Новый факт требует подтверждения.":$"{S(f,"confidence")} · {S(f,"visibility")} · {S(f,"provenance")}");
            var kind=Input(S(f,"kind",""));var value=Input(S(f,"value",""),true);var evidence=Input(S(f,"evidence","Личное подтверждение"));var visibility=Visibility(S(f,"visibility","private"));
            Field(card,"Категория",kind);Field(card,"Факт",value);Field(card,"Основание",evidence);Field(card,"Видимость",visibility);
            var actions=Actions(Action(f==null?"Добавить":"Сохранить изменения",async()=>{var data=new{kind=kind.Text,value=value.Text,evidence=evidence.Text,visibility=Selected(visibility)};if(id==0)await api.Post("career-facts",data);else await api.Patch($"career-facts/{id}",data);await LoadPage();},true));
            if(f!=null&&S(f,"confidence")!="confirmed") {var confirm=Check("Подтверждаю сохранённую версию факта");card.Children.Add(confirm);actions.Children.Add(Action("Подтвердить",async()=>{if(confirm.IsChecked!=true)throw new InvalidOperationException("Подтверди точность сохранённого факта.");if(value.Text!=S(f,"value")||kind.Text!=S(f,"kind")||evidence.Text!=S(f,"evidence")||Selected(visibility)!=S(f,"visibility"))throw new InvalidOperationException("Сначала сохрани изменения.");await Mutate($"career-facts/{id}/confirm");}));}card.Children.Add(actions);AddFolded(card,f==null?"Добавить факт":S(f,"kind"),f==null?"Новый факт":$"#{id} · {S(f,"confidence")} · {Truncate(S(f,"value"),120)}");
        }
    }
    private async Task Resumes()
    {
        var families=await api!.Get("resumes");var facts=await api.Get("career-facts");
        var newFamily=Card("Семейство резюме");var name=Input();Field(newFamily,"Название",name);newFamily.Children.Add(Action("Создать семейство",()=>Mutate("resumes",new{family=name.Text}),true));AddFolded(newFamily,"Создать семейство резюме","Новая роль или направление");
        foreach(var f in Rows(families))
        {
            var id=Num(f,"id");var p=Card(S(f,"family"),$"Семейство #{id}");var title=Input(S(f,"family"));Field(p,"Заголовок версии",title);var checks=new List<(int Id,CheckBox Control)>();
            foreach(var fact in Rows(facts).Where(x=>S(x,"confidence")=="confirmed"&&S(x,"visibility")=="public"&&S(x,"provenance")=="USER_SUPPLIED")){var check=Check($"#{S(fact,"id")} · {S(fact,"value")}");checks.Add((Num(fact,"id"),check));p.Children.Add(check);}
            if(checks.Count==0)p.Children.Add(Line("Нет подтверждённых публичных фактов. Пополните Master Profile.",true));
            var own=Check("Для ChatGPT: заголовок содержит только мои собственные материалы");p.Children.Add(own);
            p.Children.Add(Actions(Action("Предложить версию",()=>Mutate($"resumes/{id}/propose-changes",new{title=title.Text,fact_ids=checks.Where(x=>x.Control.IsChecked==true).Select(x=>x.Id).ToArray()}),true),Action("Подобрать факты ChatGPT",()=>Mutate($"resumes/{id}/propose-ai",new{title=title.Text,chatgpt=true,own_material=own.IsChecked==true})),Action("Подобрать факты локальной LLM",()=>Mutate($"resumes/{id}/propose-ai",new{title=title.Text,cloud=false}))));
            foreach(var c in Rows(f,"changes")){var cid=Num(c,"id");p.Children.Add(Details($"Изменение #{cid} · {S(c,"status")}",S(c,"diff")));if(S(c,"status")=="pending")p.Children.Add(Actions(Action("Утвердить изменение",()=>Mutate($"resume-changes/{cid}/approve")),Action("Отклонить",()=>Mutate($"resume-changes/{cid}/reject"))));}
            foreach(var v in Rows(f,"versions")){var vid=Num(v,"id");p.Children.Add(Details($"Версия #{vid}",Json(v["content"])));var exports=Actions();foreach(var ext in new[]{"docx","pdf","md","json"})exports.Children.Add(Action(ext.ToUpperInvariant(),()=>Save($"resume-versions/{vid}/export?fmt={ext}",$"resume-{vid}.{ext}")));p.Children.Add(exports);}AddFolded(p,S(f,"family"),$"Версий: {Rows(f,"versions").Count()} · Изменений: {Rows(f,"changes").Count()}");
            if(Rows(f,"versions").Any())
            {
                var link=Input(S(f,"hh_resume_id","")==""?"":"https://hh.ru/resume/"+S(f,"hh_resume_id"));var linkedVersion=Choice(Rows(f,"versions").Select(z=>(S(z,"id"),$"Версия #{S(z,"id")}")));var checkedLink=Check("Я сравнил содержимое выбранной версии с опубликованным резюме HH и подтверждаю привязку");
                Field(p,"Ссылка на существующее резюме HH",link);Field(p,"Локальная версия",linkedVersion);p.Children.Add(checkedLink);p.Children.Add(Action("Сохранить подтверждённую привязку",async()=>{if(checkedLink.IsChecked!=true)throw new InvalidOperationException("Сначала сравните содержание.");await Mutate($"resumes/{id}/link-hh",new{url=link.Text,version_id=SelectedId(linkedVersion),user_confirmed=true});}));
            }
        }
    }
    private async Task Applications()
    {
        var vacancies=await api!.Get("vacancies?limit=100");var resumes=await api.Get("resumes");var profiles=await api.Get("search-profiles");var applications=await api.Get("applications");
        var history=await api.Get("integrations/hh/ui-history");
        var observedIds=Rows(history).Select(h=>S(h,"external_id")).ToHashSet();
        var observed=Card("История HH · наблюдения",$"{Rows(history).Count()} записей с обычного сайта. Не подменяют подтверждённые события и не создают отклики.");
        foreach(var h in Rows(history)){var row=Line($"{S(h,"title")} · {S(h,"employer")} · {S(h,"state") switch {"interview"=>"Собеседование","rejection"=>"Отказ","viewed"=>"Просмотрен","not_viewed"=>"Не просмотрен","waiting"=>"Ожидание","invitation"=>"Приглашение",_=>S(h,"state")}} · {S(h,"displayed_date")}",true);observed.Children.Add(row);}
        var oldVacancy=Choice(Rows(vacancies).Where(x=>observedIds.Contains(S(x,"external_id"))).Select(x=>(S(x,"id"),$"{S(x,"title")} · {S(x,"employer")}")));
        var oldResume=Choice(Rows(resumes).SelectMany(x=>Rows(x,"versions").Select(z=>(S(z,"id"),$"{S(x,"family")} · #{S(z,"id")}"))));
        var sentDate=new DatePicker{Margin=new Thickness(0,3,0,8)};
        var verifiedSent=Check("Подтверждаю реальные отправку, дату и выбранную версию резюме");
        Field(observed,"Прошлый отклик",oldVacancy);Field(observed,"Фактически использованная версия резюме",oldResume);Field(observed,"Дата реальной отправки (указать самостоятельно)",sentDate);observed.Children.Add(verifiedSent);
        observed.Children.Add(Action("Зафиксировать прошлую отправку для аналитики",async()=>{if(verifiedSent.IsChecked!=true||sentDate.SelectedDate==null)throw new InvalidOperationException("Подтвердите событие и фактическую дату.");await Mutate("applications/record-history",new{vacancy_id=SelectedId(oldVacancy),resume_version_id=SelectedId(oldResume),event_date=sentDate.SelectedDate.Value.ToString("yyyy-MM-dd"),user_confirmed=true});},true));
        var historyText=Input("",true);historyText.MaxHeight=200;var historyPreview=Input("",true);historyPreview.IsReadOnly=true;historyPreview.MaxHeight=160;
        Field(observed,"Пакет JSON (items из обычного интерфейса)",historyText);
        observed.Children.Add(Action("Проверить пакет",async()=>{var payload=JsonNode.Parse(historyText.Text)?.AsObject()??throw new InvalidOperationException("Введите JSON.");payload["confirm"]=false;historyPreview.Text=Json(await api.Post("integrations/hh/ui-history",payload));}));
        Field(observed,"Предпросмотр",historyPreview);var historyConfirm=Check("Подтверждаю локальный импорт наблюдений");
        observed.Children.Add(historyConfirm);observed.Children.Add(Action("Сохранить наблюдения",async()=>{if(historyConfirm.IsChecked!=true)throw new InvalidOperationException("Подтвердите локальный импорт.");var payload=JsonNode.Parse(historyText.Text)?.AsObject()??throw new InvalidOperationException("Введите JSON.");payload["confirm"]=true;await api.Post("integrations/hh/ui-history",payload);await LoadPage();},true));AddFolded(observed,"История HH",$"{Rows(history).Count()} наблюдений · отдельно от фактических событий",Rows(history).Count()>0);
        var p=Card("Новый черновик", "Никаких отправок. История HH исключена из нового черновика. Действия «утвердить» и «симуляция» работают только с локальной базой.");var v=Choice(Rows(vacancies).Where(x=>S(x,"provenance")!="DEMO"&&!observedIds.Contains(S(x,"external_id"))).Select(x=>(S(x,"id"),$"{S(x,"title")} · {S(x,"employer")}")));var r=Choice(Rows(resumes).SelectMany(x=>Rows(x,"versions").Select(z=>(S(z,"id"),$"{S(x,"family")} · #{S(z,"id")}"))));var profile=ProfilesChoice(profiles);var style=Choice([("short","Короткое"),("medium","Среднее"),("full","Полное")]);
        Field(p,"Вакансия",v);Field(p,"Утверждённая версия резюме",r);Field(p,"Стратегия",profile);Field(p,"Стиль письма",style);p.Children.Add(Action("Подготовить черновик",()=>Mutate("applications/prepare",new{vacancy_id=SelectedId(v),resume_version_id=SelectedId(r),profile_id=SelectedId(profile),style=Selected(style)}),true));AddFolded(p,"Новый черновик","Подготовка письма из утверждённой версии резюме");
        var styleProfile=await api.Get("applications/style-profile");var styleCard=Card("Персональный стиль", "Стиль хранится отдельно от профессиональных фактов; учитывается при подготовке и редактуре каждого письма.");styleCard.Children.Add(Line(S(styleProfile,"rules")));styleCard.Children.Add(Details("Правила из твоих исправлений",Json(styleProfile?["learned"])));AddFolded(styleCard,"Персональный стиль","Правила и обратная связь");
        var reviewed=Card("Проверенные RAG-письма", "Факты сверяются с актуальным публичным RAG. Индивидуальный текст требует содержательной проверки по показанным основаниям; пакет не отправляет отклики.");
        var reviewText=Input("",true);reviewText.MaxHeight=220;var reviewPreview=Input("",true);reviewPreview.IsReadOnly=true;reviewPreview.MaxHeight=320;
        var reviewConfirm=Check("Проверил тексты и согласен сохранить локальные письма");string? previewed=null;
        reviewed.Children.Add(Action("Открыть пакет JSON",()=>{var file=PickFile("Пакет RAG|*.json");if(file!=null){reviewText.Text=System.IO.File.ReadAllText(file);previewed=null;reviewConfirm.IsChecked=false;}return Task.CompletedTask;}));
        Field(reviewed,"Пакет проверенных фактов",reviewText);
        reviewed.Children.Add(Action("Предпросмотр RAG-писем",async()=>{var payload=JsonNode.Parse(reviewText.Text)?.AsObject()??throw new InvalidOperationException("Введите пакет JSON.");payload["confirmed"]=false;var result=await api.Post("applications/reviewed-rag-letters",payload);reviewPreview.Text=string.Join("\n\n────────────\n\n",Rows(result,"rows").Select(x=>$"#{S(x,"application_id")} · {S(x,"employer")}\n{S(x,"letter")}\nОснования:\n"+string.Join("\n",Rows(x,"evidence").Select(f=>$"#{S(f,"id")} · {S(f,"value")}"))));previewed=reviewText.Text;reviewConfirm.IsChecked=false;},true));
        Field(reviewed,"Предпросмотр",reviewPreview);reviewed.Children.Add(reviewConfirm);
        reviewed.Children.Add(Action("Сохранить проверенные письма",async()=>{if(reviewConfirm.IsChecked!=true||previewed!=reviewText.Text)throw new InvalidOperationException("Сначала проверьте неизменённый пакет и подтвердите тексты.");var payload=JsonNode.Parse(reviewText.Text)?.AsObject()??throw new InvalidOperationException("Введите пакет JSON.");payload["confirmed"]=true;var result=await api.Post("applications/reviewed-rag-letters",payload);await LoadPage();ShowDialog("Локальные RAG-письма",$"Сохранено: {S(result,"count")}. Внешней отправки не было.");},true));
        AddFolded(reviewed,"Проверенные RAG-письма","Пакетная персонализация без отправки");
        foreach(var a in Rows(applications))
        {
            var id=Num(a,"id");var state=S(a,"technical_state");var card=Card(S(a,"title"),$"{S(a,"employer")} · #{id} · {state} · версия #{S(a,"resume_version_id")}");card.Children.Add(Details("Сопроводительное письмо",S(a,"letter")));card.Children.Add(Details("События",Json(a["events"])));
            card.Children.Add(Line($"Метод письма: {S(a,"letter_method")} · факты: {Json(a["letter_fact_ids"])}",true));
            var block=S(a,"letter_block","");var isBlocked=block!=""&&block!="null";var actions=Actions();if(state!="rag_pending"&&!isBlocked)actions.Children.Add(Action("Копировать письмо",()=>{Copy(S(a,"letter",""));return Task.CompletedTask;}));else card.Children.Add(Line(isBlocked?block:"RAG ещё не завершил проверку. Повторите подготовку перед согласованием.",true));
            if(S(a,"manual_url","")!="")actions.Children.Add(Action("Открыть вакансию HH",()=>{OpenOriginal(S(a,"manual_url"));return Task.CompletedTask;}));
            if(state is "ready_for_approval" or "rag_pending"){
                actions.Children.Add(Action("Персонализировать по RAG",async()=>{var result=await api.Post($"applications/{id}/rag-letter");await LoadPage();ShowDialog("Подготовка письма",S(result,"status")=="draft_ready"?S(result,"letter")+"\n\nОценка: "+Json(result?["quality"]):S(result,"reason")+"\n"+Json(result?["analysis"]));},true));
                var edit=Input(S(a,"letter",""),true);edit.MaxHeight=220;var why=Input("",true);var rule=Input("",true);var ids=Input(Json(a["letter_fact_ids"]));var confirmStyle=Check("Подтверждаю факты и разрешаю учиться на правке");var editor=Card("Исправить письмо", "Агент самостоятельно анализирует изменения. Пояснение и правило можно указать по желанию; правка не становится фактом RAG.");Field(editor,"Исправленный текст",edit);Field(editor,"ID подтверждённых фактов (JSON)",ids);Field(editor,"Что не понравилось (необязательно)",why);Field(editor,"Правило для следующих писем (необязательно)",rule);editor.Children.Add(confirmStyle);editor.Children.Add(Action("Сохранить письмо и правку стиля",async()=>{if(confirmStyle.IsChecked!=true)throw new InvalidOperationException("Подтверди текст и разрешение на обучение.");var factIds=JsonNode.Parse(ids.Text)??throw new InvalidOperationException("Укажите факты.");await Mutate("applications/style-feedback",new{application_id=id,correction=edit.Text,reason=why.Text,style_rule=rule.Text,fact_ids=factIds,confirmed=true});},true));card.Children.Add(editor);
            }
            if(state=="rag_pending")actions.Children.Add(Action("Отменить черновик",()=>Mutate($"applications/{id}/cancel")));
            if(state is "ready_for_approval" or "needs_user" or "approved") {if(!isBlocked)actions.Children.Add(Action("Утвердить локально",async()=>{var result=await api.Post($"applications/{id}/approve");approvalIds[id]=Num(result,"approval_id");await LoadPage();}));actions.Children.Add(Action("Отменить черновик",()=>Mutate($"applications/{id}/cancel")));}
            if(approvalIds.TryGetValue(id,out var approval)&&state=="approved") actions.Children.Add(Action("Симуляция отправки",()=>Mutate($"applications/{id}/submit",new{approval_id=approval}),true));card.Children.Add(actions);
            var e=Choice([("submitted","Отклик отправлен мной вручную"),("viewed","Просмотр"),("invitation","Приглашение"),("rejection","Отказ"),("interview_scheduled","Собеседование назначено"),("interview_completed","Собеседование пройдено"),("offer","Оффер"),("accepted","Принято"),("salary_confirmed","Зарплата подтверждена")]);var day=new DatePicker{SelectedDate=DateTime.Today,Margin=new Thickness(0,4,0,9)};var salary=Input();var confirm=Check("Подтверждаю, что событие действительно произошло");Field(card,"Фактическое событие",e);Field(card,"Дата",day);Field(card,"Net зарплата, если подтверждена",salary);card.Children.Add(confirm);card.Children.Add(Action("Записать событие",async()=>{if(confirm.IsChecked!=true)throw new InvalidOperationException("Сначала подтвердите, что событие произошло.");await Mutate($"applications/{id}/events",new{kind=Selected(e),event_date=(day.SelectedDate??DateTime.Today).ToString("yyyy-MM-dd"),user_confirmed=true,salary_net=string.IsNullOrWhiteSpace(salary.Text)?(int?)null:int.Parse(salary.Text)});}));AddFolded(card,S(a,"title"),$"{S(a,"employer")} · {state}");
        }
        var policy=await api.Get("applications/policy");var limits=Card("Лимиты симуляции");var daily=Input(S(policy,"daily"));var weekly=Input(S(policy,"weekly"));var company=Input(S(policy,"per_company"));var missing=Input(S(policy,"no_salary_percent"));Field(limits,"В день",daily);Field(limits,"В неделю",weekly);Field(limits,"На компанию",company);Field(limits,"Без зарплаты, %",missing);limits.Children.Add(Action("Сохранить лимиты",async()=>{await api.Patch("applications/policy",new{daily=int.Parse(daily.Text),weekly=int.Parse(weekly.Text),per_company=int.Parse(company.Text),no_salary_percent=int.Parse(missing.Text)});await LoadPage();}));AddFolded(limits,"Лимиты симуляции","Настройки локальной политики");
    }
    private async Task Inbox()
    {
        var conversations=await api!.Get("conversations");var bank=await api.Get("answer-bank");var p=Card("Новый локальный диалог", "Введи тему или наблюдение. Сайт не получает сообщения.");var subject=Input();Field(p,"Тема",subject);p.Children.Add(Action("Создать",()=>Mutate("conversations",new{subject=subject.Text}),true));Add(p);
        foreach(var c in Rows(conversations))
        {
            var id=Num(c,"id");var card=Card(S(c,"subject"),$"#{id} · {S(c,"state")}");foreach(var m in Rows(c,"messages")){card.Children.Add(Line($"{S(m,"direction")} · {S(m,"status")}",true));card.Children.Add(Details(S(m,"category"),S(m,"content")));if(S(m,"direction")=="outbound_draft")card.Children.Add(Actions(Action("Копировать",()=>{Copy(S(m,"content",""));return Task.CompletedTask;}),Action("Согласовать черновик",()=>Mutate($"messages/{Num(m,"id")}/approve"))));}
            var input=Input("",true);Field(card,"Входящее сообщение, которое ты получил",input);card.Children.Add(Action("Сохранить наблюдение",()=>Mutate($"conversations/{id}/messages",new{text=input.Text})));var answer=Choice(new[]{("0","Автоматический выбор")}.Concat(Rows(bank).Select(a=>(S(a,"id"),S(a,"question")))));Field(card,"Основание ответа",answer);card.Children.Add(Action("Подготовить черновик",()=>Mutate($"conversations/{id}/draft",new{answer_id=SelectedId(answer)==0?(int?)null:SelectedId(answer)}),true));card.Children.Add(Action("Подготовить RAG-ответ",async()=>{var result=await api.Post($"conversations/{id}/rag-reply");await LoadPage();ShowDialog("Подготовка ответа",S(result,"status")=="draft_ready"?S(result,"content")+"\nФакты: "+Json(result?["fact_ids"]):S(result,"reason"));},true));AddFolded(card,S(c,"subject"),$"{S(c,"state")} · {Rows(c,"messages").Count()} сообщений");
        }
        var bankPanel=Card("Банк ответов", "Подтверждённые шаблоны для локального использования.");foreach(var b in Rows(bank))bankPanel.Children.Add(Details(S(b,"question"),$"{S(b,"answer")}\n\nПрименимость: {S(b,"applicability")}"));var q=Input();var ainput=Input("",true);var scope=Input();var confirm=Check("Подтверждаю собственный ответ");Field(bankPanel,"Вопрос",q);Field(bankPanel,"Ответ",ainput);Field(bankPanel,"Применимость",scope);bankPanel.Children.Add(confirm);bankPanel.Children.Add(Action("Добавить ответ",async()=>{if(confirm.IsChecked!=true)throw new InvalidOperationException("Подтверди ответ.");await Mutate("answer-bank",new{question=q.Text,answer=ainput.Text,applicability=scope.Text,confirmed=true});}));Add(bankPanel);
    }
}
