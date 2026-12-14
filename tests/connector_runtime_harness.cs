// Local test doubles for Microsoft's documented connector ScriptBase contract.
// No network implementation: a backend send returns only a supplied fixture.
using System;
using System.IO;
using System.Net;
using System.Net.Http;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using Newtonsoft.Json;
using Newtonsoft.Json.Linq;

public abstract class ScriptBase
{
    public IScriptContext Context { get; set; }
    public CancellationToken CancellationToken { get { return CancellationToken.None; } }
    public static StringContent CreateJsonContent(string value) { return new StringContent(value, Encoding.UTF8, "application/json"); }
    public abstract Task<HttpResponseMessage> ExecuteAsync();
}
public interface IScriptContext
{
    string OperationId { get; }
    HttpRequestMessage Request { get; }
    Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken token);
}
public class FakeContext : IScriptContext
{
    public string OperationId { get; set; }
    public HttpRequestMessage Request { get; set; }
    public string ResponseBody;
    public HttpStatusCode BackendStatus;
    public bool ThrowOnSend;
    public int SendCount;
    public Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken token)
    {
        SendCount++;
        if (ThrowOnSend) throw new HttpRequestException("synthetic outcome unknown");
        return Task.FromResult(new HttpResponseMessage(BackendStatus) { Content = ScriptBase.CreateJsonContent(ResponseBody) });
    }
}
public static class Program
{
    public static int Main(string[] args)
    {
        using var fixtureReader = new JsonTextReader(File.OpenText(args[0])) { DateParseHandling = DateParseHandling.None };
        var cases = JArray.Load(fixtureReader);
        int failures = 0;
        foreach (JObject item in cases)
        {
            var context = new FakeContext { OperationId = (string)item["operation"],
                Request = new HttpRequestMessage(HttpMethod.Post, (string)item["url"]),
                ResponseBody = (string)item["response"], ThrowOnSend = (bool)item["throw_on_send"],
                BackendStatus = (HttpStatusCode)(int)item["backend_http"] };
            context.Request.Content = ScriptBase.CreateJsonContent((string)item["request"]);
            var script = new Script { Context = context };
            using (var response = script.ExecuteAsync().GetAwaiter().GetResult())
            {
                var responseText = response.Content.ReadAsStringAsync().GetAwaiter().GetResult();
                using var bodyReader = new JsonTextReader(new StringReader(responseText)) { DateParseHandling = DateParseHandling.None };
                var body = JObject.Load(bodyReader);
                bool ok = (int)response.StatusCode == (int)item["expected_http"]
                    && context.SendCount == (int)item["expected_sends"]
                    && response.Content.Headers.ContentType.MediaType == "application/json"
                    && JToken.DeepEquals(body, item["expected_body"]);
                if (!ok) failures++;
                Console.WriteLine((string)item["name"] + ": " + (ok ? "PASS" : "FAIL")
                    + " http=" + (int)response.StatusCode + " sends=" + context.SendCount
                    + " reason=" + (string)body["reason"]);
            }
        }
        Console.WriteLine("Runtime cases=" + cases.Count + " failures=" + failures + " network_calls=0");
        return failures == 0 ? 0 : 1;
    }
}
