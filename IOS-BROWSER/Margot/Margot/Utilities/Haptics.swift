import UIKit

@MainActor
enum Haptics {
    private static let lightImpact = UIImpactFeedbackGenerator(style: .light)
    private static let mediumImpact = UIImpactFeedbackGenerator(style: .medium)
    private static let notification = UINotificationFeedbackGenerator()
    private static let selectionFeedback = UISelectionFeedbackGenerator()

    static func light() {
        perform {
            lightImpact.prepare()
            lightImpact.impactOccurred()
        }
    }

    static func medium() {
        perform {
            mediumImpact.prepare()
            mediumImpact.impactOccurred()
        }
    }

    static func success() {
        perform {
            notification.prepare()
            notification.notificationOccurred(.success)
        }
    }

    static func error() {
        perform {
            notification.prepare()
            notification.notificationOccurred(.error)
        }
    }

    static func selection() {
        perform {
            selectionFeedback.prepare()
            selectionFeedback.selectionChanged()
        }
    }

    private static func perform(_ action: () -> Void) {
#if targetEnvironment(simulator)
        return
#else
        action()
#endif
    }
}
