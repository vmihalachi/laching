#if os(macOS)
    import LachingCompanion
    import LachingCompanionUI
    import LachingCore
    import LachingTesting
    import SwiftUI
    import XCTest

    @MainActor
    final class SettingsRowsTests: XCTestCase {
        private let settings = CompanionSettings(store: InMemorySettingsStore(), defaults: .fixture)

        func testATimePickerRoundTripsTheMinuteOfTheDay() {
            var calendar = Calendar(identifier: .gregorian)
            calendar.timeZone = TimeZone(identifier: "Europe/Rome")!
            let start = ActiveHoursEditor<DefaultToggleStyle>.minuteBinding(settings, \.activeStartMinute, calendar: calendar)
            settings.activeStartMinute = 9 * 60 + 30
            XCTAssertEqual(calendar.dateComponents([.hour, .minute], from: start.wrappedValue), DateComponents(hour: 9, minute: 30))
            start.wrappedValue = calendar.date(bySettingHour: 17, minute: 45, second: 0, of: Date())!
            XCTAssertEqual(settings.activeStartMinute, 17 * 60 + 45)
        }

        func testTheEndOfTheDayShowsAsItsLastMinute() {
            // 24:00 (1440) is a valid end, "the end of the day"; the picker has no 24:00, so it shows 23:59, as on Windows.
            let calendar = Self.calendar(zone: "Europe/Rome")
            let end = ActiveHoursEditor<DefaultToggleStyle>.minuteBinding(settings, \.activeEndMinute, calendar: calendar)
            settings.activeEndMinute = 24 * 60
            XCTAssertEqual(end.wrappedValue, calendar.date(bySettingHour: 23, minute: 59, second: 0, of: Self.referenceDay))
            XCTAssertEqual(settings.activeEndMinute, 24 * 60, "showing it does not save it")
            // Moving the picker saves what it shows, the way Windows does: 23:59 is 1439.
            end.wrappedValue = calendar.date(bySettingHour: 23, minute: 59, second: 0, of: Self.referenceDay)!
            XCTAssertEqual(settings.activeEndMinute, 24 * 60 - 1)
            settings.activeStartMinute = -5
            let start = ActiveHoursEditor<DefaultToggleStyle>.minuteBinding(settings, \.activeStartMinute, calendar: calendar)
            XCTAssertEqual(start.wrappedValue, calendar.date(bySettingHour: 0, minute: 0, second: 0, of: Self.referenceDay))
        }

        /// Noon UTC on 2001-01-15, the day the editors set their times on: no time zone skips a minute of it.
        private static let referenceDay = Date(timeIntervalSinceReferenceDate: 14 * 86_400 + 12 * 3_600)

        private static func calendar(_ identifier: Calendar.Identifier = .gregorian, zone: String) -> Calendar {
            var calendar = Calendar(identifier: identifier)
            calendar.timeZone = TimeZone(identifier: zone)!
            return calendar
        }

        func testATimePickerShowsTheStoredTimeOnADayWithNoSkippedHour() {
            // On the day the clocks go forward 02:30 does not exist (in New York; 00:30 in Santiago), and a date set on
            // today would show the next valid time instead. Buddhist and Persian years are not Gregorian ones.
            let cases: [(Calendar, Int)] = [
                (Self.calendar(zone: "America/New_York"), 150), (Self.calendar(zone: "Europe/Rome"), 150),
                (Self.calendar(zone: "America/Santiago"), 30), (Self.calendar(.buddhist, zone: "Asia/Bangkok"), 150),
                (Self.calendar(.persian, zone: "Asia/Tehran"), 30),
            ]
            for (calendar, minute) in cases {
                let start = ActiveHoursEditor<DefaultToggleStyle>.minuteBinding(settings, \.activeStartMinute, calendar: calendar)
                settings.activeStartMinute = minute
                let expected = calendar.date(bySettingHour: minute / 60, minute: minute % 60, second: 0, of: Self.referenceDay)
                XCTAssertEqual(start.wrappedValue, expected, "\(calendar.identifier) \(calendar.timeZone.identifier)")
            }
        }

        func testATimePickerShowsEveryQuarterHourInEveryTimeZone() {
            for zone in TimeZone.knownTimeZoneIdentifiers {
                let calendar = Self.calendar(zone: zone)
                let start = ActiveHoursEditor<DefaultToggleStyle>.minuteBinding(settings, \.activeStartMinute, calendar: calendar)
                let moved = stride(from: 0, to: 1440, by: 15).filter { minute in
                    settings.activeStartMinute = minute
                    let shown = calendar.dateComponents([.hour, .minute], from: start.wrappedValue)
                    return shown != DateComponents(hour: minute / 60, minute: minute % 60)
                }
                XCTAssertEqual(moved, [], zone)
            }
        }

        func testQuietHoursHave24LabelsInEveryTimeZone() {
            let locale = Locale(identifier: "en_US")
            for zone in TimeZone.knownTimeZoneIdentifiers {
                let calendar = Self.calendar(zone: zone)
                let labels = (0..<24).map { QuietHoursEditor<DefaultToggleStyle>.label($0, locale: locale, calendar: calendar) }
                XCTAssertEqual(Set(labels).count, 24, "\(zone): \(labels)")
            }
        }

        func testTheWeekdaysStartWhereTheCalendarStartsItsWeek() {
            XCTAssertEqual(ActiveHoursEditor<DefaultToggleStyle>.orderedWeekdays(firstWeekday: 1), [1, 2, 3, 4, 5, 6, 7])
            XCTAssertEqual(ActiveHoursEditor<DefaultToggleStyle>.orderedWeekdays(firstWeekday: 2), [2, 3, 4, 5, 6, 7, 1])
            XCTAssertEqual(ActiveHoursEditor<DefaultToggleStyle>.orderedWeekdays(firstWeekday: 7), [7, 1, 2, 3, 4, 5, 6])
        }

        func testQuietHoursAreLabelledTheWayTheLocaleWritesHours() {
            var calendar = Calendar(identifier: .gregorian)
            calendar.timeZone = TimeZone(identifier: "UTC")!
            let american = QuietHoursEditor<DefaultToggleStyle>.label(15, locale: Locale(identifier: "en_US"), calendar: calendar)
            let german = QuietHoursEditor<DefaultToggleStyle>.label(15, locale: Locale(identifier: "de_DE"), calendar: calendar)
            XCTAssertTrue(american.contains("3") && american.contains("PM"), american)
            XCTAssertTrue(german.contains("15") && !german.contains("PM"), german)
        }

        func testChannelAndFlavorBindingsWriteThrough() {
            var turned: [(Channels, Bool)] = []
            let chime = settings.binding(for: .chime) { channel, on in turned.append((channel, on)) }
            XCTAssertFalse(chime.wrappedValue)
            chime.wrappedValue = true
            XCTAssertEqual(turned.map(\.0), [.chime])
            XCTAssertEqual(turned.map(\.1), [true])

            let flavor = settings.binding(for: FixtureIDs.flavorB)
            XCTAssertTrue(flavor.wrappedValue)
            flavor.wrappedValue = false
            XCTAssertEqual(settings.phraseFlavors, [FixtureIDs.flavorA, FixtureIDs.flavorC])
            flavor.wrappedValue = true
            XCTAssertEqual(settings.phraseFlavors, FixtureIDs.flavors)
        }

        func testMutedCountIgnoresRetiredLines() {
            settings.mutedPhraseIDs = ["general-a1", "morning-1", "retired-line"]
            XCTAssertEqual(settings.mutedCount(in: .fixture), 2)
        }
    }
#endif
