#if os(macOS)
    import LachingStore
    import LachingTesting
    import XCTest

    @MainActor
    final class CompanionModelFixtureTests: XCTestCase {
        private static func check(_ hour: Int) async {
            let catalog = ProductCatalog(unlockables: ["example"], tips: [])
            let fixture = CompanionModelFixture(catalog: catalog, start: ConformanceSupport.monday(hour))
            fixture.store.set(string: String(hour), forKey: "test")
            fixture.clock.advance(minutes: 5)
            fixture.backend.owned = ["example"]
            fixture.notifier.post(line: String(hour))
            await Task.yield()

            let next = CompanionModelFixture(catalog: catalog)
            XCTAssertNil(next.store.string(forKey: "test"))
            XCTAssertEqual(next.clock.now, ConformanceSupport.monday(10))
            XCTAssertTrue(next.backend.owned.isEmpty)
            XCTAssertTrue(next.notifier.posted.isEmpty)
            XCTAssertEqual(next.notifier.requests, 0)
            XCTAssertEqual(fixture.store.string(forKey: "test"), String(hour))
            XCTAssertEqual(fixture.clock.now, ConformanceSupport.monday(hour, 5))
            XCTAssertEqual(fixture.notifier.posted, [String(hour)])
        }

        func testOverlappingAndRepeatedFixturesKeepTheirOwnState() async {
            async let early: Void = Self.check(9)
            async let late: Void = Self.check(17)
            _ = await (early, late)
            await Self.check(9)
        }
    }
#endif
