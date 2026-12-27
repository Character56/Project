using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.IO.Compression;
using System.Net;
using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using System.Threading.Tasks;
using System.Windows.Forms;

[assembly: AssemblyTitle("AINCRAD — Путь мечника")]
[assembly: AssemblyProduct("AINCRAD")]
[assembly: AssemblyFileVersion("1.0.0.0")]

internal static class WindowsLauncher
{
    private static readonly Assembly LauncherAssembly = Assembly.GetExecutingAssembly();
    private static readonly string Root = Path.Combine(
        Environment.GetEnvironmentVariable("LOCALAPPDATA") ??
        Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "AINCRAD");
    private static readonly string LogPath = Path.Combine(Root, "launcher.log");
    private static readonly object LogLock = new object();
    private static int exitCode = 1;

    [STAThread]
    private static int Main(string[] args)
    {
        if (args.Length == 1 && args[0] == "--verify-bundle")
        {
            try { return Run(true, null, null); }
            catch (Exception error) { RecordError(error); return 1; }
        }

        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        using (var form = new Form())
        using (var message = new Label())
        using (var bar = new ProgressBar())
        {
            form.Text = "AINCRAD — запуск";
            form.ClientSize = new Size(420, 110);
            form.StartPosition = FormStartPosition.CenterScreen;
            form.FormBorderStyle = FormBorderStyle.FixedDialog;
            form.MaximizeBox = false;
            form.Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
            message.SetBounds(18, 18, 384, 44);
            message.Text = "Подготовка игры…";
            bar.SetBounds(18, 72, 384, 15);
            bar.Style = ProgressBarStyle.Marquee;
            form.Controls.AddRange(new Control[] { message, bar });
            form.Shown += async delegate
            {
                var progress = new Progress<string>(text => message.Text = text);
                try
                {
                    exitCode = await Task.Run(() => Run(false, progress, () =>
                        form.BeginInvoke(new Action(form.Hide))));
                }
                catch (Exception error)
                {
                    RecordError(error);
                    MessageBox.Show(error.Message + "\n\nЖурнал запуска\n" + LogPath,
                        "AINCRAD — ошибка запуска", MessageBoxButtons.OK, MessageBoxIcon.Error);
                }
                finally { form.Close(); }
            };
            Application.Run(form);
        }
        return exitCode;
    }

    private static int Run(bool verify, IProgress<string> progress, Action hideLauncher)
    {
        Directory.CreateDirectory(Root);
        FileStream instance;
        try
        {
            instance = File.Open(Path.Combine(Root, "game.lock"), FileMode.OpenOrCreate,
                FileAccess.ReadWrite, FileShare.None);
        }
        catch (IOException error)
        {
            throw new InvalidOperationException("Закройте другое окно AINCRAD и повторите запуск.", error);
        }
        using (instance)
        {
            File.WriteAllText(LogPath, DateTime.Now.ToString("O") + Environment.NewLine);
            string releaseId;
            using (var reader = new StreamReader(LauncherAssembly.GetManifestResourceStream("release-id")))
                releaseId = reader.ReadToEnd().Trim();
            string releases = Path.Combine(Root, "runtime");
            string release = Path.Combine(releases, releaseId);
            string data = Path.Combine(Root, "data");
            Directory.CreateDirectory(releases);
            Directory.CreateDirectory(data);
            if (!Ready(release))
                Install(release, data, progress);
            if (verify)
                return RunPython(release, data, true, null);

            ImportSaves(data);
            if (progress != null) progress.Report("Открытие игры…");
            if (RunPython(release, data, false, hideLauncher) != 0)
                throw new InvalidOperationException("Игра завершилась с ошибкой. Для запуска нужен драйвер с OpenGL 3.3.");
            return 0;
        }
    }

    private static bool Ready(string folder)
    {
        return File.Exists(Path.Combine(folder, "ready")) &&
            File.Exists(Path.Combine(folder, "python", "python.exe")) &&
            File.Exists(Path.Combine(folder, "game", "main.py")) &&
            Directory.Exists(Path.Combine(folder, "python", "packages", "arcade"));
    }

    private static void Install(string release, string data, IProgress<string> progress)
    {
        string stage = release + ".installing";
        if (Directory.Exists(stage)) Directory.Delete(stage, true);
        string python = Path.Combine(stage, "python");
        string packages = Path.Combine(python, "packages");
        string game = Path.Combine(stage, "game");
        Directory.CreateDirectory(packages);
        try
        {
            ServicePointManager.SecurityProtocol = SecurityProtocolType.Tls12;
            using (var reader = new StreamReader(LauncherAssembly.GetManifestResourceStream("windows-runtime.lock")))
            {
                string line;
                while ((line = reader.ReadLine()) != null)
                {
                    if (String.IsNullOrWhiteSpace(line)) continue;
                    string[] fields = line.Split(' ');
                    var uri = new Uri(fields[0]);
                    string name = Path.GetFileName(uri.LocalPath);
                    if (progress != null) progress.Report("Скачивание библиотек\n" + name);
                    string archive = Path.Combine(stage, name);
                    Download(uri, fields[1], archive);
                    ZipFile.ExtractToDirectory(archive, name.EndsWith(".whl") ? packages : python);
                    File.Delete(archive);
                }
            }
            File.WriteAllText(Path.Combine(python, "python313._pth"),
                "python313.zip\r\n.\r\npackages\r\n..\\game\r\n", Encoding.ASCII);
            if (progress != null) progress.Report("Распаковка и проверка игры…");
            using (var stream = LauncherAssembly.GetManifestResourceStream("game.zip"))
            using (var archive = new ZipArchive(stream))
                archive.ExtractToDirectory(game);
            if (RunPython(stage, data, true, null) != 0)
                throw new InvalidOperationException("Проверка установленных файлов завершилась ошибкой.");
            File.WriteAllText(Path.Combine(stage, "ready"), "1");
            if (Directory.Exists(release)) Directory.Delete(release, true);
            Directory.Move(stage, release);
        }
        finally
        {
            if (Directory.Exists(stage)) Directory.Delete(stage, true);
        }
    }

    private static void Download(Uri uri, string expected, string path)
    {
        WriteLog("Downloading " + uri);
        try
        {
            var request = WebRequest.CreateHttp(uri);
            request.Timeout = 40000;
            request.ReadWriteTimeout = 40000;
            using (var response = request.GetResponse())
            using (var source = response.GetResponseStream())
            using (var file = File.Create(path))
                source.CopyTo(file);
        }
        catch (WebException error)
        {
            throw new InvalidOperationException("Не удалось скачать библиотеки. Проверьте подключение к интернету и запустите EXE ещё раз.", error);
        }
        using (var sha = SHA256.Create())
        using (var file = File.OpenRead(path))
        {
            string actual = BitConverter.ToString(sha.ComputeHash(file)).Replace("-", "");
            if (!String.Equals(expected, actual, StringComparison.OrdinalIgnoreCase))
                throw new InvalidDataException("Не прошла проверка файла " + Path.GetFileName(path));
        }
    }

    private static void ImportSaves(string data)
    {
        string marker = Path.Combine(data, ".legacy-checked");
        if (File.Exists(marker)) return;
        foreach (string name in new[] { "arcade_save.json", "arcade_settings.json" })
        {
            string source = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, name);
            string target = Path.Combine(data, name);
            if (File.Exists(source) && !File.Exists(target)) File.Copy(source, target);
        }
        File.WriteAllText(marker, "1");
    }

    private static int RunPython(string release, string data, bool verify, Action afterStart)
    {
        var start = new ProcessStartInfo
        {
            FileName = Path.Combine(release, "python", "python.exe"),
            WorkingDirectory = Path.Combine(release, "game"),
            Arguments = "-X utf8 main.py" + (verify ? " --verify-bundle" : ""),
            UseShellExecute = false,
            CreateNoWindow = true,
            RedirectStandardOutput = true,
            RedirectStandardError = true,
            StandardOutputEncoding = Encoding.UTF8,
            StandardErrorEncoding = Encoding.UTF8
        };
        start.EnvironmentVariables["AINCRAD_USER_DIR"] = data;
        using (var child = Process.Start(start))
        {
            child.OutputDataReceived += (_, line) => WriteLog(line.Data);
            child.ErrorDataReceived += (_, line) => WriteLog(line.Data);
            child.BeginOutputReadLine();
            child.BeginErrorReadLine();
            if (afterStart != null) afterStart();
            child.WaitForExit();
            return child.ExitCode;
        }
    }

    private static void RecordError(Exception error)
    {
        try { WriteLog(error.ToString()); }
        catch (IOException) { }
        catch (UnauthorizedAccessException) { }
    }

    private static void WriteLog(string line)
    {
        if (line == null) return;
        lock (LogLock) File.AppendAllText(LogPath, line + Environment.NewLine);
    }
}
