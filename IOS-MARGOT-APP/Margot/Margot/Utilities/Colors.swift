import SwiftUI

extension Color {
    // Margot brand colors
    static let margotBackground = Color(red: 0.02, green: 0.02, blue: 0.03)
    static let margotBackgroundGradientStart = Color(red: 0.16, green: 0.18, blue: 0.20)
    static let margotBackgroundGradientMid = Color(red: 0.06, green: 0.06, blue: 0.07)
    static let margotBackgroundGradientEnd = Color(red: 0.02, green: 0.02, blue: 0.03)

    // Text colors
    static let margotText = Color.white
    static let margotTextSecondary = Color.white.opacity(0.7)
    static let margotTextMuted = Color.white.opacity(0.5)

    // Accent colors
    static let margotGreen = Color(red: 0.13, green: 0.77, blue: 0.37)  // #22c55e
    static let margotOrange = Color(red: 0.98, green: 0.45, blue: 0.09) // #f97316

    // UI elements
    static let margotInputBackground = Color.white.opacity(0.08)
    static let margotBorder = Color.white.opacity(0.1)
}
