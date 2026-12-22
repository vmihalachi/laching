using Laching.Windows.Shell;
using Windows.ApplicationModel;

namespace Laching.Windows.Tests.Shell;

public sealed class AppFeedbackTests
{
    private readonly AppFeedback feedback = new("hello+support@example.com", "1");

    [Fact]
    public void AddressOnlyByDefault() =>
        Assert.Equal("mailto:hello+support@example.com", feedback.MailUri.AbsoluteUri);

    [Fact]
    public void DraftIncludesTheFullPackageVersionAndEscapesTheBody()
    {
        var version = AppFeedback.VersionString(new PackageVersion { Major = 1, Minor = 2, Build = 34, Revision = 5 });
        var uri = feedback.DraftUri("A & B", version, "Windows 10.0.26100", "PC+1 #5%");
        Assert.Equal("mailto:hello+support@example.com", uri.GetLeftPart(UriPartial.Path));
        Assert.Contains("PC%2B1", uri.Query);
        Assert.DoesNotContain("&", uri.Query);
        Assert.Equal("?body=\r\n\r\n───────────────\r\nA & B 1.2.34.5\r\nWindows 10.0.26100 · PC+1 #5%", Uri.UnescapeDataString(uri.Query));
    }

    [Fact]
    public void MissingMetadataOmitsEmptyParts() =>
        Assert.EndsWith("\r\nApp\r\nWindows", Uri.UnescapeDataString(feedback.DraftUri("App", "", "Windows", null).Query));
}
