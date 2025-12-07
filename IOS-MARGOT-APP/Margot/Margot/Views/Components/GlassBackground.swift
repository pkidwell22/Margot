import SwiftUI

struct GlassBackground: View {
    @State private var animateGradient = false

    var body: some View {
        ZStack {
            // Base dark gradient
            LinearGradient(
                colors: [
                    Color(red: 0.08, green: 0.08, blue: 0.12),
                    Color(red: 0.04, green: 0.04, blue: 0.06),
                    Color(red: 0.02, green: 0.02, blue: 0.04)
                ],
                startPoint: .topLeading,
                endPoint: .bottomTrailing
            )

            // Ambient glow orbs (subtle, slow animation)
            Circle()
                .fill(
                    RadialGradient(
                        colors: [
                            Color.margotGreen.opacity(0.15),
                            Color.margotGreen.opacity(0.05),
                            Color.clear
                        ],
                        center: .center,
                        startRadius: 0,
                        endRadius: 200
                    )
                )
                .frame(width: 400, height: 400)
                .offset(
                    x: animateGradient ? 50 : -50,
                    y: animateGradient ? -100 : -150
                )
                .blur(radius: 60)

            Circle()
                .fill(
                    RadialGradient(
                        colors: [
                            Color(red: 0.2, green: 0.3, blue: 0.5).opacity(0.12),
                            Color.clear
                        ],
                        center: .center,
                        startRadius: 0,
                        endRadius: 180
                    )
                )
                .frame(width: 360, height: 360)
                .offset(
                    x: animateGradient ? -80 : -30,
                    y: animateGradient ? 200 : 250
                )
                .blur(radius: 50)
        }
        .ignoresSafeArea()
        .onAppear {
            withAnimation(
                .easeInOut(duration: 8)
                .repeatForever(autoreverses: true)
            ) {
                animateGradient = true
            }
        }
    }
}

#Preview {
    GlassBackground()
}
