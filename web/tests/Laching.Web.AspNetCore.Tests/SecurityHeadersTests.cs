using System.Net;
using Microsoft.AspNetCore.Builder;
using Microsoft.AspNetCore.Http;
using Microsoft.AspNetCore.TestHost;

namespace Laching.Web.AspNetCore.Tests;

public sealed class SecurityHeadersTests
{
    [Fact]
    public async Task The_nonce_the_page_reads_reaches_the_policy()
    {
        await using var app = TestApp.Create("Production");
        app.UseSecurityHeaders(nonce => $"script-src 'nonce-{nonce}'");
        app.MapGet("/", (HttpContext context) => context.GetCspNonce());
        await app.StartAsync();
        var client = app.GetTestClient();

        using var first = await client.GetAsync("/");
        using var second = await client.GetAsync("/");
        var nonce = await first.Content.ReadAsStringAsync();

        Assert.Equal($"script-src 'nonce-{nonce}'", first.Headers.GetValues("Content-Security-Policy").Single());
        Assert.Equal(16, Convert.FromBase64String(nonce).Length);
        Assert.NotEqual(nonce, await second.Content.ReadAsStringAsync());
        Assert.False(first.Headers.Contains("Content-Security-Policy-Report-Only"));
    }

    [Fact]
    public async Task Report_only_sends_the_policy_in_the_report_only_header()
    {
        await using var app = TestApp.Create("Production");
        app.UseSecurityHeaders(nonce => $"script-src 'nonce-{nonce}'", reportOnly: true);
        app.MapGet("/", () => "ok");
        await app.StartAsync();

        using var response = await app.GetTestClient().GetAsync("/");

        Assert.StartsWith("script-src 'nonce-", response.Headers.GetValues("Content-Security-Policy-Report-Only").Single(), StringComparison.Ordinal);
        Assert.False(response.Headers.Contains("Content-Security-Policy"));
    }

    [Fact]
    public async Task Sends_the_fixed_headers_and_HSTS_only_over_HTTPS()
    {
        await using var app = TestApp.Create("Production");
        app.UseSecurityHeaders(_ => "default-src 'none'");
        app.MapGet("/", () => "ok");
        await app.StartAsync();
        var client = app.GetTestClient();

        using var http = await client.GetAsync("http://localhost/");
        Assert.Equal("nosniff", http.Headers.GetValues("X-Content-Type-Options").Single());
        Assert.Equal("DENY", http.Headers.GetValues("X-Frame-Options").Single());
        Assert.Equal("strict-origin-when-cross-origin", http.Headers.GetValues("Referrer-Policy").Single());
        Assert.Contains("camera=()", http.Headers.GetValues("Permissions-Policy").Single(), StringComparison.Ordinal);
        Assert.False(http.Headers.Contains("Strict-Transport-Security"));

        using var https = await client.GetAsync("https://localhost/");
        Assert.Equal("max-age=31536000", https.Headers.GetValues("Strict-Transport-Security").Single());
    }

    [Theory]
    [InlineData(false)]
    [InlineData(true)]
    public async Task The_headers_survive_an_exception_handler_that_clears_the_response(bool handlerFirst)
    {
        await using var app = TestApp.Create("Production");
        if (!handlerFirst)
        {
            app.UseSecurityHeaders(_ => "default-src 'none'");
        }

        app.UseExceptionHandler(error => error.Run(context => context.Response.WriteAsync("<h1>Sorry</h1>")));
        if (handlerFirst)
        {
            app.UseSecurityHeaders(_ => "default-src 'none'");
        }

        app.MapGet("/", string () => throw new InvalidOperationException("boom"));
        await app.StartAsync();

        using var response = await app.GetTestClient().GetAsync("https://localhost/");

        Assert.Equal(HttpStatusCode.InternalServerError, response.StatusCode);
        Assert.Equal("<h1>Sorry</h1>", await response.Content.ReadAsStringAsync());
        Assert.Equal("nosniff", response.Headers.GetValues("X-Content-Type-Options").Single());
        Assert.Equal("DENY", response.Headers.GetValues("X-Frame-Options").Single());
        Assert.Equal("strict-origin-when-cross-origin", response.Headers.GetValues("Referrer-Policy").Single());
        Assert.Contains("camera=()", response.Headers.GetValues("Permissions-Policy").Single(), StringComparison.Ordinal);
        Assert.Equal("default-src 'none'", response.Headers.GetValues("Content-Security-Policy").Single());
        Assert.Equal("max-age=31536000", response.Headers.GetValues("Strict-Transport-Security").Single());
        Assert.False(response.Headers.Contains("Content-Security-Policy-Report-Only"));
    }

    [Theory]
    [InlineData(false)]
    [InlineData(true)]
    public async Task An_error_page_reads_the_nonce_its_policy_carries(bool handlerFirst)
    {
        await using var app = TestApp.Create("Production");
        if (!handlerFirst)
        {
            app.UseSecurityHeaders(nonce => $"script-src 'nonce-{nonce}'");
        }

        app.UseExceptionHandler("/error");
        if (handlerFirst)
        {
            app.UseSecurityHeaders(nonce => $"script-src 'nonce-{nonce}'");
        }

        app.MapGet("/", string () => throw new InvalidOperationException("boom"));
        app.MapGet("/error", (HttpContext context) => context.GetCspNonce());
        await app.StartAsync();

        using var response = await app.GetTestClient().GetAsync("/");
        var nonce = await response.Content.ReadAsStringAsync();

        Assert.Equal(HttpStatusCode.InternalServerError, response.StatusCode);
        Assert.Equal($"script-src 'nonce-{nonce}'", response.Headers.GetValues("Content-Security-Policy").Single());
    }

    [Fact]
    public async Task A_report_only_policy_survives_an_exception_handler()
    {
        await using var app = TestApp.Create("Production");
        app.UseSecurityHeaders(_ => "default-src 'none'", reportOnly: true);
        app.UseExceptionHandler(error => error.Run(context => context.Response.WriteAsync("<h1>Sorry</h1>")));
        app.MapGet("/", string () => throw new InvalidOperationException("boom"));
        await app.StartAsync();

        using var response = await app.GetTestClient().GetAsync("/");

        Assert.Equal("default-src 'none'", response.Headers.GetValues("Content-Security-Policy-Report-Only").Single());
        Assert.False(response.Headers.Contains("Content-Security-Policy"));
        Assert.Equal("nosniff", response.Headers.GetValues("X-Content-Type-Options").Single());
    }

    [Fact]
    public async Task A_header_an_endpoint_removes_stays_removed()
    {
        await using var app = TestApp.Create("Production");
        app.UseSecurityHeaders(_ => "default-src 'none'");
        app.MapGet("/", (HttpContext context) =>
        {
            context.Response.Headers.Remove("X-Frame-Options");
            context.Response.Headers.ContentSecurityPolicy = "frame-ancestors https://example.com";
            return "embeddable";
        });
        await app.StartAsync();

        using var response = await app.GetTestClient().GetAsync("/");

        Assert.False(response.Headers.Contains("X-Frame-Options"));
        Assert.Equal("frame-ancestors https://example.com", response.Headers.GetValues("Content-Security-Policy").Single());
        Assert.Equal("nosniff", response.Headers.GetValues("X-Content-Type-Options").Single());
    }

    [Fact]
    public async Task The_developer_exception_page_gets_the_fixed_headers_and_no_policy()
    {
        await using var app = TestApp.Create("Development");
        app.UseSecurityHeaders(nonce => $"script-src 'nonce-{nonce}'");
        app.MapGet("/", string () => throw new InvalidOperationException("boom"));
        await app.StartAsync();

        using var request = new HttpRequestMessage(HttpMethod.Get, "https://localhost/");
        request.Headers.Accept.ParseAdd("text/html");
        using var response = await app.GetTestClient().SendAsync(request);

        Assert.Equal(HttpStatusCode.InternalServerError, response.StatusCode);
        Assert.Contains("<script", await response.Content.ReadAsStringAsync(), StringComparison.Ordinal);
        Assert.Equal("nosniff", response.Headers.GetValues("X-Content-Type-Options").Single());
        Assert.Equal("DENY", response.Headers.GetValues("X-Frame-Options").Single());
        Assert.False(response.Headers.Contains("Content-Security-Policy"));
        Assert.False(response.Headers.Contains("Strict-Transport-Security"));
    }

    [Fact]
    public async Task Reading_the_nonce_without_the_middleware_throws()
    {
        await using var app = TestApp.Create("Production");
        app.MapGet("/", (HttpContext context) => context.GetCspNonce());
        await app.StartAsync();

        await Assert.ThrowsAsync<InvalidOperationException>(() => app.GetTestClient().GetAsync("/"));
    }
}
