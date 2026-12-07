#if os(macOS)
    import LachingCompanion
    import SwiftUI

    /// Noon UTC on 2001-01-15, the day the settings editors set a time of day on. No time zone skips a minute of that
    /// day, where today can be the day the clocks go forward: an hour set on it would come back as the next one.
    let fullClockDay = Date(timeIntervalSinceReferenceDate: 14 * 86_400 + 12 * 3_600)

    /// The active hours' from / to time pickers and the weekday chips (in the order the user's calendar starts its week),
    /// for Settings and onboarding. Every word is the app's; the chips take the app's toggle style.
    public struct ActiveHoursEditor<Chip: ToggleStyle>: View {
        @Bindable var settings: CompanionSettings
        let activeHours: Text
        let from: Text
        let to: Text
        let between: Text
        let days: Text
        let chipStyle: Chip

        /// `from` and `to` label the pickers for VoiceOver; `between` sits between them ("to").
        public init(
            settings: CompanionSettings, activeHours: Text, from: Text, to: Text, between: Text, days: Text, chipStyle: Chip
        ) {
            self.settings = settings
            self.activeHours = activeHours
            self.from = from
            self.to = to
            self.between = between
            self.days = days
            self.chipStyle = chipStyle
        }

        private static var weekdaySymbols: [String] { Calendar.current.veryShortWeekdaySymbols }  // index 0 = Sunday

        public var body: some View {
            VStack(alignment: .leading, spacing: Space.item) {
                HStack {
                    activeHours
                    Spacer()
                    DatePicker(selection: Self.minuteBinding(settings, \.activeStartMinute), displayedComponents: .hourAndMinute) {
                        from
                    }
                    .labelsHidden()
                    between
                    DatePicker(selection: Self.minuteBinding(settings, \.activeEndMinute), displayedComponents: .hourAndMinute) {
                        to
                    }
                    .labelsHidden()
                }
                HStack(spacing: Space.snug) {
                    days
                    Spacer()
                    ForEach(Self.orderedWeekdays(firstWeekday: Calendar.current.firstWeekday), id: \.self) { day in
                        Toggle(Self.weekdaySymbols[day - 1], isOn: Self.weekdayBinding(settings, day))
                            .toggleStyle(chipStyle)
                    }
                }
            }
        }

        /// The weekdays (1 = Sunday … 7 = Saturday) from `firstWeekday` on.
        public static func orderedWeekdays(firstWeekday: Int) -> [Int] {
            (0..<7).map { (firstWeekday - 1 + $0) % 7 + 1 }
        }

        /// A minute of the day (`activeStartMinute`, `activeEndMinute`) as a date at that time, for a time picker: on a fixed
        /// day (`fullClockDay`), never today. The end of the day (24:00, 1440) shows as its last minute, 23:59, which the
        /// picker saves as 1439 only when the user moves it, as on Windows.
        public static func minuteBinding(
            _ settings: CompanionSettings, _ key: ReferenceWritableKeyPath<CompanionSettings, Int>, calendar: Calendar = .current
        ) -> Binding<Date> {
            Binding(
                get: {
                    let minute = min(max(settings[keyPath: key], 0), 24 * 60 - 1)
                    return calendar.date(bySettingHour: minute / 60, minute: minute % 60, second: 0, of: fullClockDay) ?? fullClockDay
                },
                set: { date in
                    let components = calendar.dateComponents([.hour, .minute], from: date)
                    settings[keyPath: key] = (components.hour ?? 0) * 60 + (components.minute ?? 0)
                }
            )
        }

        private static func weekdayBinding(_ settings: CompanionSettings, _ day: Int) -> Binding<Bool> {
            Binding(
                get: { settings.activeWeekdays.contains(day) },
                set: { on in
                    if on { settings.activeWeekdays.insert(day) } else { settings.activeWeekdays.remove(day) }
                }
            )
        }
    }
#endif
