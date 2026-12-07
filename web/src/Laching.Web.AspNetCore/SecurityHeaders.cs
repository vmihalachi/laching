using System.Security.Cryptography;
using Microsoft.AspNetCore.Builder;
using Microsoft.AspNetCore.Http;
using Microsoft.Extensions.Hosting;

namespace Laching.Web.AspNetCore;

/// <summary>
/// Security headers sent by the app itself, so they hold without the edge: HSTS on HTTPS outside Development,
/// <c>nosniff</c>, <c>DENY</c> framing, a strict referrer policy, a permissions policy that turns off camera,
/// geolocation, microphone, payment and USB, and a content security policy with a fresh nonce per request.
/// </summary>
public static class SecurityHeaders
{
    private static readonly object NonceKey = new();

    private static readonly (string Name, string Value)[] FixedHeaders =
    [
        ("X-Content-Type-Options", "nosniff"),
        ("X-Frame-Options", "DENY"),
        ("Referrer-Policy", "strict-origin-when-cross-origin"),
        ("Permissions-Policy", "camera=(), geolocation=(), microphone=(), payment=(), usb=()"),
    ];

    /// <summary>
    /// Adds the headers to every response of the middleware after it, so call it early.
    /// <paramref name="contentSecurityPolicy"/> receives the per-request nonce that inline and framework scripts must
    /// carry; read it in components with <see cref="GetCspNonce"/>. With <paramref name="reportOnly"/> the policy
    /// goes in <c>Content-Security-Policy-Report-Only</c>. An exception handler that clears the response gets the headers
    /// back, with the same nonce; in Development it gets them without the policy, which would block the developer
    /// exception page's own script and style. A header that an endpoint removes or replaces stays as the endpoint
    /// left it.
    /// </summary>
    public static WebApplication UseSecurityHeaders(this WebApplication app, Func<string, string> contentSecurityPolicy, bool reportOnly = false)
    {
        ArgumentNullException.ThrowIfNull(app);
        ArgumentNullException.ThrowIfNull(contentSecurityPolicy);

        var development = app.Environment.IsDevelopment();

        app.Use((context, next) =>
        {
            // An exception handler that runs the pipeline again comes through here twice: the error page must read
            // the nonce its policy carries, so the first one is kept.
            if (context.Items[NonceKey] is not string nonce)
            {
                nonce = Convert.ToBase64String(RandomNumberGenerator.GetBytes(16));
                context.Items[NonceKey] = nonce;
            }

            var policy = contentSecurityPolicy(nonce);
            var hsts = !development && context.Request.IsHttps;
            Set(context.Response.Headers, hsts, policy, reportOnly);

            // Exception handlers call Response.Clear(), which drops the headers and keeps this callback. None of
            // the headers left means the response was cleared; one missing means an endpoint removed it.
            context.Response.OnStarting(() =>
            {
                var headers = context.Response.Headers;
                if (FixedHeaders.All(header => !headers.ContainsKey(header.Name))
                    && !headers.ContainsKey("Content-Security-Policy")
                    && !headers.ContainsKey("Content-Security-Policy-Report-Only"))
                {
                    Set(headers, hsts, development ? null : policy, reportOnly);
                }

                return Task.CompletedTask;
            });

            return next(context);
        });

        return app;
    }

    private static void Set(IHeaderDictionary headers, bool hsts, string? policy, bool reportOnly)
    {
        if (hsts)
        {
            headers.StrictTransportSecurity = "max-age=31536000";
        }

        foreach (var (name, value) in FixedHeaders)
        {
            headers[name] = value;
        }

        if (policy is not null)
        {
            headers[reportOnly ? "Content-Security-Policy-Report-Only" : "Content-Security-Policy"] = policy;
        }
    }

    /// <summary>
    /// Returns the content security policy nonce for the current request.
    /// </summary>
    public static string GetCspNonce(this HttpContext context)
    {
        ArgumentNullException.ThrowIfNull(context);

        return context.Items[NonceKey] as string
            ?? throw new InvalidOperationException($"Call {nameof(UseSecurityHeaders)} before reading the nonce.");
    }
}
