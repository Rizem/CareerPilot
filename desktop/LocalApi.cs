using System.Diagnostics;
using System.IO;
using System.Net.Http;
using System.Reflection;
using System.Text;
using System.Text.Json;
using System.Text.Json.Nodes;

namespace CareerPilot.Desktop;

internal sealed class LocalApi : IDisposable
{
    private readonly HttpClient _http = new(new HttpClientHandler { UseProxy = false, AllowAutoRedirect = false }) { BaseAddress = new Uri("http://127.0.0.1:8768/api/v1/"), Timeout = TimeSpan.FromSeconds(900) };
    private Process? _ownedBackend;
    public string Root { get; }
    public LocalApi()
    {
        _http.DefaultRequestHeaders.Add("X-CareerPilot-Client", "local");
        Root = FindRoot(AppContext.BaseDirectory);
    }
    internal static string FindRoot(string start)
    {
        static bool IsRoot(string p) => File.Exists(Path.Combine(p, "Start_CareerPilot_Agent.cmd")) && File.Exists(Path.Combine(p, "backend", "app", "main.py"));
        var folder = new DirectoryInfo(start);
        while (folder != null) { if (IsRoot(folder.FullName)) return folder.FullName; folder = folder.Parent; }
        // Only an explicit installation tree is supported; no build-machine paths.
        throw new InvalidOperationException("Не найдена установленная папка CareerPilot Agent. Запустите CareerPilot.exe из исходной папки проекта.");
    }
    public async Task Connect()
    {
        if (await IsReady()) return;
        if (_ownedBackend is { HasExited: false }) throw new InvalidOperationException("Локальное ядро запускается. Нажмите «Повторить».");
        var backend = Path.Combine(Root, "backend");
        var executable = Path.Combine(backend, ".venv", "Scripts", "python.exe");
        if (!File.Exists(executable)) throw new InvalidOperationException("Не найден Python в backend/.venv. Сначала установите зависимости проекта.");
        var info = new ProcessStartInfo(executable) { WorkingDirectory = backend, UseShellExecute = false, CreateNoWindow = true, WindowStyle = ProcessWindowStyle.Hidden };
        foreach (var arg in new[] { "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8768", "--no-access-log" }) info.ArgumentList.Add(arg);
        info.Environment["CAREERPILOT_PORT"] = "8768";
        info.Environment["CAREERPILOT_DATA_DIR"] = Path.Combine(Root, "data");
        _ownedBackend = Process.Start(info) ?? throw new InvalidOperationException("Не удалось запустить ядро.");
        for (int i = 0; i < 40; i++)
        {
            if (await IsReady()) return;
            if (_ownedBackend.HasExited) throw new InvalidOperationException("Ядро завершилось при запуске. Проверьте порт 8768 и файл базы.");
            await Task.Delay(750);
        }
        throw new InvalidOperationException("Ядро не ответило на порту 8768. Проверьте разрешения локального запуска.");
    }
    private async Task<bool> IsReady()
    {
        try
        {
            using var cancel = new CancellationTokenSource(TimeSpan.FromSeconds(2));
            using var health = await _http.GetAsync("health", cancel.Token);
            if (!health.IsSuccessStatusCode) return false;
            var payload = JsonNode.Parse(await health.Content.ReadAsStringAsync(cancel.Token));
            if (payload?["api_revision"]?.ToString() != "pilot-13")
                throw new InvalidOperationException("На порту 8768 работает несовместимое ядро CareerPilot. Закрой приложение и запусти Restart_CareerPilot_Backend.cmd из папки проекта.");
            using var marker = await _http.GetAsync("agent/dashboard", cancel.Token);
            return marker.IsSuccessStatusCode && JsonNode.Parse(await marker.Content.ReadAsStringAsync(cancel.Token))?["confirmed_facts"] != null;
        }
        catch (HttpRequestException) { return false; }
        catch (OperationCanceledException) { return false; }
        catch (JsonException) { return false; }
    }
    public Task<JsonNode?> Get(string path) => Request(HttpMethod.Get, path);
    public Task<JsonNode?> Post(string path, object? data = null) => Request(HttpMethod.Post, path, data);
    public Task<JsonNode?> Patch(string path, object data) => Request(HttpMethod.Patch, path, data);
    public Task<JsonNode?> Delete(string path) => Request(HttpMethod.Delete, path);
    private async Task<JsonNode?> Request(HttpMethod method, string path, object? data = null)
    {
        using var request = new HttpRequestMessage(method, path);
        if (data != null) request.Content = new StringContent(JsonSerializer.Serialize(data), Encoding.UTF8, "application/json");
        using var response = await _http.SendAsync(request);
        return await Decode(response);
    }
    private static async Task<JsonNode?> Decode(HttpResponseMessage response)
    {
        var text = await response.Content.ReadAsStringAsync();
        if (!response.IsSuccessStatusCode)
        {
            string message;
            try { message = JsonNode.Parse(text)?["detail"]?.ToString() ?? "Ошибка запроса"; }
            catch (JsonException) { message = "Локальное ядро вернуло ошибку"; }
            throw new InvalidOperationException($"{(int)response.StatusCode}: {message}");
        }
        return JsonNode.Parse(text);
    }
    public async Task<byte[]> Download(string path)
    {
        using var response = await _http.GetAsync(path);
        if (!response.IsSuccessStatusCode) await Decode(response);
        return await response.Content.ReadAsByteArrayAsync();
    }
    public async Task<JsonNode?> Upload(string path, string file)
    {
        await using var input = File.OpenRead(file);
        if (input.Length > 10_000_000) throw new InvalidOperationException("Документ больше 10 МБ.");
        using var form = new MultipartFormDataContent();
        form.Add(new StreamContent(input), "file", Path.GetFileName(file));
        using var response = await _http.PostAsync(path, form);
        return await Decode(response);
    }
    public void Dispose()
    {
        // An already running core is never terminated. For our own process, SQLite handles recovery.
        try { if (_ownedBackend is { HasExited: false }) _ownedBackend.Kill(entireProcessTree: true); }
        catch (InvalidOperationException) { }
        catch (System.ComponentModel.Win32Exception) { }
        _ownedBackend?.Dispose();
        _http.Dispose();
    }
}
