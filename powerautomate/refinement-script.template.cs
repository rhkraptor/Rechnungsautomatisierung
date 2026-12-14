// Materialize with build_ai_transport.py. No credential values belong here.
// Uses the documented ScriptBase/IScriptContext custom-connector contract.
using System;
using System.Linq;
using System.Net;
using System.Net.Http;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading.Tasks;
using Newtonsoft.Json;
using Newtonsoft.Json.Linq;

public class Script : ScriptBase
{
    private const string ExpectedHost = @@HOST@@;
    private const string ExpectedModel = @@RETURNED_MODEL@@;
    private const string ExpectedRequest = @@REQUEST@@;
    private static readonly string[] Fields = { "VendorName", "InvoiceId", "InvoiceDate", "InvoiceTotal", "DueDate" };

    private static JObject ParseObject(string text, int limit)
    {
        if (String.IsNullOrWhiteSpace(text) || text.Length > limit) throw new FormatException();
        using (var reader = new JsonTextReader(new System.IO.StringReader(text)))
        {
            reader.MaxDepth = 32;
            reader.DateParseHandling = DateParseHandling.None;
            reader.FloatParseHandling = FloatParseHandling.Decimal;
            var value = JObject.Load(reader, new JsonLoadSettings { DuplicatePropertyNameHandling = DuplicatePropertyNameHandling.Error });
            if (reader.Read()) throw new FormatException();
            return value;
        }
    }

    private static bool Keys(JObject value, params string[] keys)
    {
        return value != null && value.Properties().Select(p => p.Name).OrderBy(n => n, StringComparer.Ordinal)
            .SequenceEqual(keys.OrderBy(n => n, StringComparer.Ordinal));
    }

    private static bool IsNull(JToken value) { return value != null && value.Type == JTokenType.Null; }
    private static string Text(JToken value)
    {
        if (value == null || value.Type != JTokenType.String) throw new FormatException();
        return (string)value;
    }
    private static bool Match(string value, string pattern)
    {
        return Regex.IsMatch(value, pattern, RegexOptions.CultureInvariant, TimeSpan.FromSeconds(1));
    }
    private static long Count(JToken value)
    {
        if (value == null || value.Type != JTokenType.Integer) throw new FormatException();
        long count = (long)value;
        if (count < 0) throw new FormatException();
        return count;
    }
    private static decimal Money(string value)
    {
        if (!Match(value, @"\A-?\d+(?:\.\d+)?\z")) throw new FormatException();
        using (var reader = new JsonTextReader(new System.IO.StringReader(value)))
        {
            reader.FloatParseHandling = FloatParseHandling.Decimal;
            try
            {
                if (!reader.Read() || (reader.TokenType != JsonToken.Integer && reader.TokenType != JsonToken.Float))
                    throw new FormatException();
                decimal result = Convert.ToDecimal(reader.Value);
                if (reader.Read()) throw new FormatException();
                return result;
            }
            catch (JsonException) { throw new FormatException(); }
        }
    }
    private HttpResponseMessage Rejected(string reason)
    {
        var response = new HttpResponseMessage((HttpStatusCode)422);
        response.Content = CreateJsonContent(new JObject { ["reason"] = reason,
            ["ProcessingStatus"] = "Datenextraktion fehlgeschlagen", ["automatic_approval"] = false }.ToString(Newtonsoft.Json.Formatting.None));
        return response;
    }

    public override async Task<HttpResponseMessage> ExecuteAsync()
    {
        string source;
        try
        {
            string operation = this.Context.OperationId;
            if (operation != "RefineInvoice" && operation != Convert.ToBase64String(Encoding.UTF8.GetBytes("RefineInvoice")))
                return Rejected("operation_not_allowed");
            Uri uri = this.Context.Request.RequestUri;
            if (this.Context.Request.Method != HttpMethod.Post || uri.Scheme != "https" || uri.Port != 443
                || !String.IsNullOrEmpty(uri.UserInfo) || !String.IsNullOrEmpty(uri.Query) || !String.IsNullOrEmpty(uri.Fragment)
                || uri.Host != ExpectedHost || uri.AbsolutePath != "/openai/v1/chat/completions")
                return Rejected("backend_route_not_allowed");
            var request = ParseObject(await this.Context.Request.Content.ReadAsStringAsync().ConfigureAwait(false), 100000);
            source = Text(request["messages"][1]["content"]);
            if (String.IsNullOrWhiteSpace(source) || source.Length > 12000) return Rejected("source_content_missing_or_too_large");
            var expected = ParseObject(ExpectedRequest, 100000);
            expected["messages"][1]["content"] = source;
            if (!JToken.DeepEquals(expected, request)) return Rejected("request_differs_from_reviewed_contract");
        }
        catch (Exception) { return Rejected("invalid_refinement_request"); }

        // Exactly one explicit backend send. Platform-level behavior still
        // requires native proof; this code never loops or retries a request.
        HttpResponseMessage backend;
        try { backend = await this.Context.SendAsync(this.Context.Request, this.CancellationToken).ConfigureAwait(false); }
        catch (Exception) { return Rejected("backend_outcome_uncertain_no_retry"); }
        using (backend)
        {
            if (!backend.IsSuccessStatusCode) return Rejected("backend_http_failure_no_retry");
            try
            {
                var response = ParseObject(await backend.Content.ReadAsStringAsync().ConfigureAwait(false), 100000);
                if (Text(response["model"]) != ExpectedModel) return Rejected("refinement_model_unverified");
                var choices = response["choices"] as JArray;
                if (choices == null || choices.Count != 1) return Rejected("refinement_choice_invalid");
                var choice = choices[0] as JObject;
                var message = choice["message"] as JObject;
                if (Text(choice["finish_reason"]) != "stop" || Text(message["role"]) != "assistant"
                    || (message["refusal"] != null && !IsNull(message["refusal"]) && (string)message["refusal"] != "")
                    || (message["tool_calls"] != null && !IsNull(message["tool_calls"]))
                    || (message["function_call"] != null && !IsNull(message["function_call"])))
                    return Rejected("refinement_incomplete_or_refused_no_retry");
                var usage = response["usage"] as JObject;
                long input = Count(usage["prompt_tokens"]), output = Count(usage["completion_tokens"]), total = Count(usage["total_tokens"]);
                if (output > 1024 || total < input || total - input != output) return Rejected("refinement_usage_unverified");
                var fields = ParseObject(Text(message["content"]), 40000);
                if (!Keys(fields, Fields)) return Rejected("refinement_schema_invalid");
                var values = new JObject();
                bool requiredMissing = false;
                foreach (string name in Fields)
                {
                    var field = fields[name] as JObject;
                    bool money = name == "InvoiceTotal";
                    if (!(money ? Keys(field, "value", "evidence", "currency") : Keys(field, "value", "evidence")))
                        return Rejected("refinement_schema_invalid");
                    if (IsNull(field["value"]))
                    {
                        if (!IsNull(field["evidence"]) || (money && !IsNull(field["currency"])))
                            return Rejected("null_field_has_unsupported_metadata");
                        values[name] = null;
                        if (name != "DueDate") requiredMissing = true;
                        continue;
                    }
                    string value = Text(field["value"]), evidence = Text(field["evidence"]);
                    if (String.IsNullOrWhiteSpace(value) || String.IsNullOrWhiteSpace(evidence)
                        || source.IndexOf(evidence, StringComparison.Ordinal) < 0) return Rejected("field_missing_source_grounding");
                    if (money)
                    {
                        if (value.Length > 255) return Rejected("refinement_value_exceeds_register_limit");
                        decimal amount = Money(value);
                        bool supported = false;
                        foreach (Match token in Regex.Matches(evidence, @"(?<![\d.,])-?\d+(?:[.,]\d+)*(?![\d.,])", RegexOptions.CultureInvariant, TimeSpan.FromSeconds(1)))
                        {
                            string numeric = token.Value.Contains(",") ? token.Value.Replace(".", "").Replace(",", ".") : token.Value;
                            try { if (Money(numeric) == amount) supported = true; }
                            catch (FormatException) { }
                            catch (OverflowException) { }
                        }
                        if (!supported) return Rejected("amount_not_supported_by_evidence");
                        if (!IsNull(field["currency"]) && (Text(field["currency"]) != "EUR" || !source.Contains("EUR")))
                            return Rejected("currency_not_supported_by_source");
                        values["GrossCanonical"] = value;
                        values["CurrencyCode"] = field["currency"].DeepClone();
                    }
                    else if (name == "InvoiceDate" || name == "DueDate")
                    {
                        if (!Match(value, @"\A[0-9]{4}-[0-9]{2}-[0-9]{2}\z")) return Rejected("invalid_calendar_date");
                        var date = new DateTime(Int32.Parse(value.Substring(0, 4)), Int32.Parse(value.Substring(5, 2)), Int32.Parse(value.Substring(8, 2)));
                        string localDate = date.Day.ToString().PadLeft(2, '0') + "." + date.Month.ToString().PadLeft(2, '0') + "." + date.Year.ToString().PadLeft(4, '0');
                        if (!evidence.Contains(value) && !evidence.Contains(localDate))
                            return Rejected("date_not_supported_by_evidence");
                    }
                    else
                    {
                        string normalized = Regex.Replace(value.Trim(), @"\s+", " ");
                        if (Regex.Replace(evidence.Trim(), @"\s+", " ").IndexOf(normalized, StringComparison.Ordinal) < 0)
                            return Rejected("text_value_not_supported_by_evidence");
                        if (value.Length > 255) return Rejected("refinement_value_exceeds_register_limit");
                    }
                    values[name] = value;
                }
                var result = new JObject { ["model"] = ExpectedModel, ["usage"] = usage.DeepClone(),
                    ["validatedFields"] = fields, ["values"] = values, ["source_grounding_validated"] = true,
                    ["ProcessingStatus"] = requiredMissing ? "Pflichtfelder fehlen" : "Pflichtfelder geprüft",
                    ["automatic_approval"] = false, ["manual_review_required"] = true,
                    ["semantic_assignment_verified"] = false, ["filing_completed"] = false };
                var success = new HttpResponseMessage(HttpStatusCode.OK);
                success.Content = CreateJsonContent(result.ToString(Newtonsoft.Json.Formatting.None));
                return success;
            }
            catch (Exception) { return Rejected("refinement_schema_or_source_grounding_invalid"); }
        }
    }
}
