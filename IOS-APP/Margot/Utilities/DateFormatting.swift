import Foundation

extension Date {
    /// Abbreviated relative timestamp (e.g. "2 min. ago", "1 hr. ago")
    var relativeFormatted: String {
        let formatter = RelativeDateTimeFormatter()
        formatter.unitsStyle = .abbreviated
        return formatter.localizedString(for: self, relativeTo: Date())
    }
}
