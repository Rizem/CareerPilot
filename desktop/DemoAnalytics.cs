using System.Text.Json;
using System.Text.Json.Nodes;

namespace CareerPilot.Desktop;

// A presentation scenario only. Never stored in SQLite, sent to the API or used for real advice.
internal static class DemoAnalytics
{
    private sealed record Offer(int Salary, string Role, string Employer);
    private sealed record Cohort(string Name, int Count, int Viewed, int Invited, int Interviews, Offer[] Offers);
    private static readonly Cohort[] Cohorts =
    [
        new("Head of AI / Automation",18,14,9,2,[]),
        new("IT Project Management",16,11,6,2,[new(240000,"Senior IT Project Manager","Example Studio")]),
        new("Head of Implementation",12,9,4,2,[new(180000,"Руководитель группы внедрения","Example Systems"),new(200000,"Руководитель отдела внедрения","Example Delivery")]),
        new("Head of IT / CRM",10,7,3,1,[new(180000,"Head of IT","Example Industries")])
    ];
    private sealed record Row(string Resume,int Age,string[] Milestones,int? Salary,string? OfferRole,string Employer);
    internal static JsonNode Build(int days, DateOnly? asOf=null)
    {
        var date=asOf??DateOnly.FromDateTime(DateTime.Today);
        var rows=new List<Row>();
        int c=0;
        foreach(var cohort in Cohorts)
        {
            for(int i=0;i<cohort.Count;i++)
            {
                var milestones=new List<string>{"submitted"};
                if(i<cohort.Viewed)milestones.Add("viewed");
                if(i<cohort.Invited)milestones.Add("invitation");
                if(i<cohort.Interviews)milestones.Add("interview_completed");
                bool offer=i<cohort.Offers.Length;
                if(offer)milestones.Add("offer");
                if(i>=cohort.Invited&&i<cohort.Viewed&&i%3==0)milestones.Add("rejection");
                int age=offer?16+i*4+c: i<cohort.Interviews ? 9+(i*7+c*3)%20 : 1+(i*7+c*3)%29;
                if(age<days)rows.Add(new Row(cohort.Name,age,milestones.ToArray(),offer?cohort.Offers[i].Salary:null,offer?cohort.Offers[i].Role:null,offer?cohort.Offers[i].Employer:""));
            }
            c++;
        }
        static object Metrics(IEnumerable<Row> source)
        {
            var list=source.ToList();int n=list.Count;
            var counts=new[]{"viewed","invitation","interview_completed","offer","rejection","accepted"}.ToDictionary(k=>k,k=>list.Count(r=>r.Milestones.Contains(k)));
            return new { applications_submitted=n,milestones=counts,small_sample=n<30,invitation_rate=new {rate=n==0?0.0:counts["invitation"]/(double)n} };
        }
        return JsonSerializer.SerializeToNode(new {
            source="DEMO_SYNTHETIC",
            as_of=date.ToString("yyyy-MM-dd"),days,
            overview=Metrics(rows),
            segments=rows.GroupBy(r=>r.Resume).ToDictionary(g=>g.Key,g=>Metrics(g)),
            records=rows.Select((r,i)=>new {application_id=i+1,age_days=r.Age,submitted_date=date.AddDays(-r.Age).ToString("yyyy-MM-dd"),milestones=r.Milestones,resume_name=r.Resume,confirmed_salary_net=r.Salary,offer_role=r.OfferRole,employer=r.Employer,source="DEMO_SYNTHETIC"}),
            methodology="Синтетический сценарий: целевые роли AI, IT и внедрения; удалённый формат, порог 200 000 ₽ net. Не является историей реального поиска."
        })!;
    }
}
