using System.IO;
using System.Windows;
using System.Windows.Media;
using System.Windows.Media.Imaging;

namespace CareerPilot.Desktop;

internal static class IconWriter
{
    internal static void Write(ImageSource image, string path)
    {
        int[] sizes = [16, 24, 32, 48, 64, 128, 256];
        var frames = new List<byte[]>();
        foreach (int size in sizes)
        {
            var visual = new DrawingVisual();
            using (var dc = visual.RenderOpen()) dc.DrawImage(image,new Rect(0,0,size,size));
            var bitmap = new RenderTargetBitmap(size,size,96,96,PixelFormats.Pbgra32);
            bitmap.Render(visual);
            var encoder = new PngBitmapEncoder();
            encoder.Frames.Add(BitmapFrame.Create(bitmap));
            using var memory = new MemoryStream();
            encoder.Save(memory); frames.Add(memory.ToArray());
        }
        using var writer = new BinaryWriter(File.Create(path));
        writer.Write((ushort)0); writer.Write((ushort)1); writer.Write((ushort)sizes.Length);
        int offset = 6 + 16*sizes.Length;
        for (var i=0;i<sizes.Length;i++)
        {
            byte dimension=(byte)(sizes[i]%256);
            writer.Write(dimension); writer.Write(dimension); writer.Write((byte)0); writer.Write((byte)0);
            writer.Write((ushort)1); writer.Write((ushort)32); writer.Write(frames[i].Length); writer.Write(offset);
            offset += frames[i].Length;
        }
        foreach (var frame in frames) writer.Write(frame);
    }
}
