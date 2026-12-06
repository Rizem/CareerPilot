using System.Globalization;
using System.Windows;
using System.Windows.Input;
using System.Windows.Media;

namespace CareerPilot.Desktop;

internal sealed record BiPoint(string Label,int Submitted,int Invited);
internal sealed record BiSlice(string Label,int Value,string Color);

internal abstract class BiGraphic : FrameworkElement
{
    protected static Brush Ink(string color)=>(Brush)new BrushConverter().ConvertFromString(color)!;
    protected void Label(DrawingContext dc,string value,Point at,double size=11,string color="#B3C1D2",bool center=false)
    {
        var text=new FormattedText(value,CultureInfo.GetCultureInfo("ru-RU"),FlowDirection.LeftToRight,
            new Typeface("Segoe UI"),size,Ink(color),VisualTreeHelper.GetDpi(this).PixelsPerDip);
        dc.DrawText(text,center?new Point(at.X-text.Width/2,at.Y):at);
    }
}

internal sealed class BiTrendChart(BiPoint[] points):BiGraphic
{
    private int hovered=-1;
    private Point[] submitted=[];
    private Point[] invited=[];
    protected override void OnRender(DrawingContext dc)
    {
        base.OnRender(dc);
        dc.DrawRectangle(Brushes.Transparent,null,new Rect(0,0,ActualWidth,ActualHeight));
        if(points.Length==0||ActualWidth<80||ActualHeight<65)return;
        double left=36,right=20,top=16,bottom=35,w=ActualWidth-left-right,h=ActualHeight-top-bottom;
        int maximum=Math.Max(1,points.Max(p=>Math.Max(p.Submitted,p.Invited)));
        int tick=(int)Math.Max(1,Math.Ceiling(maximum/4.0));double max=tick*4;
        var axis=new Pen(Ink("#36536A85"),1);
        for(int i=0;i<=4;i++)
        {
            double y=top+h-i*h/4;
            dc.DrawLine(axis,new Point(left,y),new Point(left+w,y));Label(dc,(i*tick).ToString(),new Point(0,y-8));
        }
        double X(int i)=>left+(points.Length==1?w/2:i*w/(points.Length-1));
        Point XY(int i,int value)=>new(X(i),top+h-value*h/max);
        submitted=points.Select((p,i)=>XY(i,p.Submitted)).ToArray();
        invited=points.Select((p,i)=>XY(i,p.Invited)).ToArray();
        var area=new StreamGeometry();
        using(var ctx=area.Open())
        {
            ctx.BeginFigure(new Point(submitted[0].X,top+h),true,true);
            foreach(var p in submitted)ctx.LineTo(p,true,false);
            ctx.LineTo(new Point(submitted[^1].X,top+h),true,false);
        }
        dc.DrawGeometry(Ink("#244DA5FF"),null,area);
        void DrawSeries(Point[] series,string color)
        {
            var pen=new Pen(Ink(color),2.5){StartLineCap=PenLineCap.Round,EndLineCap=PenLineCap.Round,LineJoin=PenLineJoin.Round};
            for(int i=1;i<series.Length;i++)dc.DrawLine(pen,series[i-1],series[i]);
            for(int i=0;i<series.Length;i++)dc.DrawEllipse(Ink(color),null,series[i],i==hovered?5:3,i==hovered?5:3);
        }
        DrawSeries(submitted,"#72B6FF");DrawSeries(invited,"#B1A0FA");
        int step=Math.Max(1,(int)Math.Ceiling(points.Length/Math.Max(2,w/70)));
        for(int i=0;i<points.Length;i+=step)Label(dc,points[i].Label,new Point(X(i),top+h+10),11,"#9BAEC5",true);
        if(hovered>=0&&hovered<points.Length)
            dc.DrawLine(new Pen(Ink("#758CA6C0"),1),new Point(X(hovered),top),new Point(X(hovered),top+h));
    }
    protected override void OnMouseMove(MouseEventArgs e)
    {
        base.OnMouseMove(e);
        if(submitted.Length==0)return;
        var x=e.GetPosition(this).X;
        int best=Enumerable.Range(0,submitted.Length).MinBy(i=>Math.Abs(submitted[i].X-x));
        if(best==hovered)return;hovered=best;
        var p=points[best];ToolTip=$"{p.Label}\nОтклики: {p.Submitted}\nПриглашения: {p.Invited}";
        InvalidateVisual();
    }
    protected override void OnMouseLeave(MouseEventArgs e){base.OnMouseLeave(e);hovered=-1;ToolTip=null;InvalidateVisual();}
}

internal sealed class BiDonutChart(BiSlice[] slices):BiGraphic
{
    private int hovered=-1;
    private static Point At(Point c,double r,double angle)
    {double a=angle*Math.PI/180;return new Point(c.X+r*Math.Cos(a),c.Y+r*Math.Sin(a));}
    protected override void OnRender(DrawingContext dc)
    {
        base.OnRender(dc);dc.DrawRectangle(Brushes.Transparent,null,new Rect(0,0,ActualWidth,ActualHeight));
        var c=new Point(ActualWidth/2,ActualHeight/2);double r=Math.Max(10,Math.Min(ActualWidth,ActualHeight)/2-12),inner=r*.69;
        int total=slices.Sum(s=>s.Value);
        dc.DrawEllipse(null,new Pen(Ink("#3242596F"),r-inner),c,(r+inner)/2,(r+inner)/2);
        double angle=-90;
        for(int i=0;i<slices.Length&&total>0;i++)
        {
            var s=slices[i];if(s.Value==0)continue;
            double sweep=360.0*s.Value/total,end=angle+Math.Min(359.999,sweep);
            double outer=r+(i==hovered?3:0);
            var geo=new StreamGeometry();
            using(var ctx=geo.Open())
            {
                ctx.BeginFigure(At(c,outer,angle),true,true);
                ctx.ArcTo(At(c,outer,end),new Size(outer,outer),0,sweep>180,SweepDirection.Clockwise,true,false);
                ctx.LineTo(At(c,inner,end),true,false);
                ctx.ArcTo(At(c,inner,angle),new Size(inner,inner),0,sweep>180,SweepDirection.Counterclockwise,true,false);
            }
            dc.DrawGeometry(Ink(s.Color),null,geo);angle+=sweep;
        }
        Label(dc,total.ToString(),new Point(c.X,c.Y-20),29,"#F4F7FA",true);
        Label(dc,"откликов",new Point(c.X,c.Y+13),12,"#AABBCC",true);
    }
    protected override void OnMouseMove(MouseEventArgs e)
    {
        base.OnMouseMove(e);var c=new Point(ActualWidth/2,ActualHeight/2);var p=e.GetPosition(this);var v=p-c;
        double r=Math.Max(10,Math.Min(ActualWidth,ActualHeight)/2-12);
        int total=slices.Sum(s=>s.Value),next=-1;
        if(total>0&&v.Length>=r*.69&&v.Length<=r+4)
        {
            double a=(Math.Atan2(v.Y,v.X)*180/Math.PI+90+360)%360,acc=0;
            for(int i=0;i<slices.Length;i++){acc+=360.0*slices[i].Value/total;if(a<acc){next=i;break;}}
        }
        if(next==hovered)return;hovered=next;ToolTip=next<0?null:$"{slices[next].Label}: {slices[next].Value} ({100.0*slices[next].Value/total:0.#}%)";InvalidateVisual();
    }
    protected override void OnMouseLeave(MouseEventArgs e){base.OnMouseLeave(e);hovered=-1;ToolTip=null;InvalidateVisual();}
}
