#if os(macOS) || os(iOS)
    @testable import LachingShell
    import XCTest

    final class AppFeedbackTests: XCTestCase {
        func testTheReviewPageAndTheMailAddressComeFromTheIDAndEmail() {
            let feedback = AppFeedback(email: "hello@example.com", appStoreID: "1234567890")
            XCTAssertEqual(feedback.reviewURL.absoluteString, "https://apps.apple.com/app/id1234567890?action=write-review")
            XCTAssertEqual(feedback.mailURL.absoluteString, "mailto:hello@example.com")
        }

        func testDraftEncodesOneEditableFooterAndLeavesTheAddressAlone() throws {
            let feedback = AppFeedback(email: "hello+support@example.com", appStoreID: "1", appName: "A & B")
            let url = feedback.mailURL(name: "A & B", version: "1.2 (34)", system: "macOS 15.1", model: "Mac+1,2 #5%")
            let parts = try XCTUnwrap(URLComponents(url: url, resolvingAgainstBaseURL: false))
            XCTAssertEqual(parts.path, feedback.email)
            XCTAssertEqual(
                parts.queryItems,
                [
                    URLQueryItem(name: "body", value: "\r\n\r\n───────────────\r\nA & B 1.2 (34)\r\nmacOS 15.1 · Mac+1,2 #5%")
                ])
            XCTAssertTrue(url.absoluteString.contains("Mac%2B1"))
            XCTAssertTrue(feedback.mailURL.absoluteString.contains("?body="))
        }

        func testMissingMetadataOmitsEmptyParts() {
            XCTAssertEqual(AppFeedback.version(short: "1.2", build: "34"), "1.2 (34)")
            XCTAssertEqual(AppFeedback.version(short: "1.2", build: nil), "1.2")
            XCTAssertEqual(AppFeedback.version(short: nil, build: "34"), "34")
            let feedback = AppFeedback(email: "hello@example.com", appStoreID: "1")
            let url = feedback.mailURL(name: "App", version: "", system: "iOS 18", model: nil)
            XCTAssertTrue(url.absoluteString.removingPercentEncoding?.hasSuffix("\r\nApp\r\niOS 18") == true)
        }
    }
#endif
