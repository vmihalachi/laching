#if os(macOS) || os(iOS)
    #if os(macOS)
        import AppKit
    #else
        import UIKit
    #endif
    import Darwin
    import Foundation
    import SwiftUI

    /// Where an app's feedback goes: the maker's email address and the App Store's write-a-review page. Opens them and
    /// copies the address; never sends anything itself. `ReviewLifecycle` (LachingStore) decides when to ask.
    public struct AppFeedback: Equatable, Sendable {
        public var email: String
        /// The app's Apple ID in App Store Connect (digits only).
        public var appStoreID: String

        /// Supply the app's display name to prefill an editable footer with its version, OS and hardware model.
        public var appName: String?

        public init(email: String, appStoreID: String, appName: String? = nil) {
            self.email = email
            self.appStoreID = appStoreID
            self.appName = appName
        }

        public var reviewURL: URL { URL(string: "https://apps.apple.com/app/id\(appStoreID)?action=write-review")! }

        /// The installed app's version and build, shared by Settings and the draft.
        public static var appVersion: String {
            let info = Bundle.main.infoDictionary
            return version(short: info?["CFBundleShortVersionString"] as? String, build: info?["CFBundleVersion"] as? String)
        }

        static func version(short: String?, build: String?) -> String {
            guard let short, !short.isEmpty else { return build ?? "" }
            guard let build, !build.isEmpty else { return short }
            return "\(short) (\(build))"
        }

        public var mailURL: URL {
            guard let appName else { return URL(string: "mailto:" + email)! }
            let os = ProcessInfo.processInfo.operatingSystemVersion
            #if os(macOS)
                let platform = "macOS"
                let key = "hw.model"
            #else
                let platform = "iOS"
                let key = "hw.machine"
            #endif
            let system = "\(platform) \(os.majorVersion).\(os.minorVersion).\(os.patchVersion)"
            return mailURL(name: appName, version: Self.appVersion, system: system, model: Self.hardwareModel(key))
        }

        // Only the hardware family identifier, never the owner's device name or a serial number.
        private static func hardwareModel(_ key: String) -> String? {
            var size = 0
            guard sysctlbyname(key, nil, &size, nil, 0) == 0, size > 1 else { return nil }
            var bytes = [UInt8](repeating: 0, count: size)
            guard sysctlbyname(key, &bytes, &size, nil, 0) == 0 else { return nil }
            return String(decoding: bytes.prefix { $0 != 0 }, as: UTF8.self)
        }

        func mailURL(name: String, version: String, system: String, model: String?) -> URL {
            let app = [name, version].filter { !$0.isEmpty }.joined(separator: " ")
            let device = [system, model].compactMap { $0 }.filter { !$0.isEmpty }.joined(separator: " · ")
            let body = "\r\n\r\n───────────────\r\n\(app)\r\n\(device)"
            let allowed = CharacterSet(charactersIn: "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-._~")
            let address = URL(string: "mailto:" + email)!
            guard let encoded = body.addingPercentEncoding(withAllowedCharacters: allowed) else { return address }
            return URL(string: address.absoluteString + "?body=" + encoded) ?? address
        }

        /// Opens the App Store on the app's review page.
        @MainActor public func openReview() {
            #if os(macOS)
                NSWorkspace.shared.open(reviewURL)
            #else
                UIApplication.shared.open(reviewURL)
            #endif
        }

        @MainActor public func copyEmail() {
            #if os(macOS)
                NSPasteboard.general.clearContents()
                NSPasteboard.general.setString(email, forType: .string)
            #else
                UIPasteboard.general.string = email
            #endif
        }
    }

    /// The words of `ContactAction`'s fallback alert, already localized by the app.
    public struct ContactCopy {
        /// The alert's title ("Contact us").
        public var title: Text
        /// The button that copies the address.
        public var copyAddress: Text
        public var cancel: Text

        public init(title: Text, copyAddress: Text, cancel: Text) {
            self.title = title
            self.copyAddress = copyAddress
            self.cancel = cancel
        }
    }

    /// A button that writes an email to `feedback.email`. When no mail app takes it, an alert shows the address with a
    /// button that copies it. The label is the app's.
    public struct ContactAction<Label: View>: View {
        let feedback: AppFeedback
        let copy: ContactCopy
        let label: () -> Label
        @Environment(\.openURL) private var openURL
        @State private var unavailable = false

        public init(feedback: AppFeedback, copy: ContactCopy, @ViewBuilder label: @escaping () -> Label) {
            self.feedback = feedback
            self.copy = copy
            self.label = label
        }

        public var body: some View {
            Button {
                openURL(feedback.mailURL) { accepted in unavailable = !accepted }
            } label: {
                label()
            }
            .alert(copy.title, isPresented: $unavailable) {
                Button {
                    feedback.copyEmail()
                } label: {
                    copy.copyAddress
                }
                Button(role: .cancel) {
                } label: {
                    copy.cancel
                }
            } message: {
                Text(verbatim: feedback.email)
            }
        }
    }
#endif
