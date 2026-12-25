// A small IronPython 2.7.12 console, the Python that pyRevit runs Poché on.
//   ipy <script.py> [arguments]      extra folders to import from: IPYPATH, separated by ;
using System;
using System.Collections.Generic;
using System.IO;
using System.Text;
using IronPython.Hosting;
using Microsoft.Scripting.Hosting;

// Revit's own errors reach a script as .NET exceptions, and IronPython shows those differently from Python's.
namespace Autodesk.Revit.Exceptions
{
    public class ApplicationException : Exception { public ApplicationException(string text) : base(text) { } }
    public class ArgumentException : ApplicationException { public ArgumentException(string text) : base(text) { } }
    public class InvalidOperationException : ApplicationException { public InvalidOperationException(string text) : base(text) { } }
}

class Program
{
    static int Main(string[] args)
    {
        var engine = Python.CreateEngine();
        var folders = new List<string> { Path.GetDirectoryName(Path.GetFullPath(args[0])), Path.Combine(AppContext.BaseDirectory, "Lib") };
        folders.AddRange((Environment.GetEnvironmentVariable("IPYPATH") ?? "").Split(';', StringSplitOptions.RemoveEmptyEntries));
        engine.SetSearchPaths(folders);
        var argv = new IronPython.Runtime.List();
        foreach (var a in args) argv.append(a);
        engine.GetSysModule().SetVariable("argv", argv);
        var scope = engine.CreateScope();
        scope.SetVariable("__name__", "__main__");
        try
        {
            engine.CreateScriptSourceFromFile(args[0], Encoding.UTF8).Execute(scope);
            return 0;
        }
        catch (Exception ex)
        {
            Console.WriteLine(engine.GetService<ExceptionOperations>().FormatException(ex));
            return 1;
        }
    }
}
