using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;
using Windows.ApplicationModel;
using Windows.ApplicationModel.DataTransfer;
using Windows.Security.ExchangeActiveSyncProvisioning;
using Windows.Services.Store;
using Windows.System;

namespace Laching.Windows.Shell;

/// <summary>The words of <see cref="AppFeedback.ContactAsync"/>'s fallback dialog, already localized by the app.</summary>
/// <param name="Title">The dialog's title ("Contact us").</param>
/// <param name="CopyAddress">The button that copies the address.</param>
/// <param name="Cancel">The button that closes it.</param>
public sealed record ContactCopy(string Title, string CopyAddress, string Cancel);

/// <summary>
/// Where an app's feedback goes: the maker's email address and the Microsoft Store's review page. Opens them, copies
/// the address and makes the Store's in-app review request; never sends anything itself, and every failure is quiet.
/// <see cref="Laching.Core.Store.ReviewLifecycle"/> decides when to ask. Mirrors Swift's <c>AppFeedback</c>
/// (LachingShell).
/// </summary>
/// <param name="Email">The maker's address.</param>
/// <param name="StoreProductId">The app's Store ID in Partner Center (like <c>9NT3SV8SQ3KD</c>).</param>
public sealed record AppFeedback(string Email, string StoreProductId)
{
    /// <summary>The Store app's write-a-review page.</summary>
    public Uri ReviewUri => new($"ms-windows-store://review/?ProductId={StoreProductId}");

    /// <summary>The web listing, for when the Store app is missing.</summary>
    public Uri ListingUri => new($"https://apps.microsoft.com/detail/{StoreProductId}");

    /// <summary>Supply the app's display name to prefill an editable footer with its version, OS and hardware model.</summary>
    public string? AppName { get; init; }

    /// <summary>The installed package version, including its build and revision, shared by Settings and the draft.</summary>
    public static string AppVersion
    {
        get
        {
            try
            {
                return VersionString(Package.Current.Id.Version);
            }
            catch { return ""; } // Unpackaged host.
        }
    }

    internal static string VersionString(PackageVersion version) =>
        $"{version.Major}.{version.Minor}.{version.Build}.{version.Revision}";

    public Uri MailUri
    {
        get
        {
            if (AppName is null) return new Uri("mailto:" + Email);
            string? model = null;
            try
            {
                // Product model only. Never include a machine name, user name or device ID.
                model = new EasClientDeviceInformation().SystemProductName;
            }
            catch { /* Hardware metadata is optional. */ }
            return DraftUri(AppName, AppVersion, $"Windows {Environment.OSVersion.Version}", model);
        }
    }

    internal Uri DraftUri(string name, string version, string system, string? model)
    {
        var app = version.Length == 0 ? name : $"{name} {version}";
        var device = string.IsNullOrWhiteSpace(model) ? system : $"{system} · {model}";
        var body = $"\r\n\r\n───────────────\r\n{app}\r\n{device}";
        return new Uri($"mailto:{Email}?body={Uri.EscapeDataString(body)}");
    }

    /// <summary>Opens the Store on the app's review page, or the web listing when the Store is unavailable.</summary>
    public async Task OpenReviewAsync()
    {
        try
        {
            if (await Launcher.LaunchUriAsync(ReviewUri)) return;
        }
        catch { /* Try the listing when the Store is unavailable. */ }
        try
        {
            await Launcher.LaunchUriAsync(ListingUri);
        }
        catch { /* A missing browser never interrupts the app. */ }
    }

    /// <summary>
    /// The Store's own rate-and-review dialog, parented to <paramref name="window"/>. Call it only after
    /// <see cref="Laching.Core.Store.ReviewLifecycle.BeginAttempt"/> returned true; the Store may still show nothing.
    /// </summary>
    public static async Task RequestReviewAsync(nint window)
    {
        try
        {
            var context = StoreContext.GetDefault();
            WinRT.Interop.InitializeWithWindow.Initialize(context, window);
            await context.RequestRateAndReviewAppAsync();
        }
        catch { /* A Store failure leaves the app as it was. */ }
    }

    /// <summary>Writes an email to <see cref="Email"/>; when no mail app takes it, a dialog over <paramref name="owner"/> offers to copy the address.</summary>
    public async Task ContactAsync(FrameworkElement owner, ContactCopy copy)
    {
        try
        {
            if (await Launcher.LaunchUriAsync(MailUri)) return;
        }
        catch { /* Fall back to the dialog. */ }
        var dialog = new ContentDialog
        {
            XamlRoot = owner.XamlRoot,
            RequestedTheme = owner.ActualTheme,
            Title = copy.Title,
            Content = Email,
            PrimaryButtonText = copy.CopyAddress,
            CloseButtonText = copy.Cancel,
        };
        try
        {
            if (await dialog.ShowAsync() == ContentDialogResult.Primary)
            {
                var data = new DataPackage();
                data.SetText(Email);
                Clipboard.SetContent(data);
            }
        }
        catch { /* The owner may have closed while the mail handler was being resolved. */ }
    }
}
