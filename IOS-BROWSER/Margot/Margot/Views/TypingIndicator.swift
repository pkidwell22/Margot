import SwiftUI

struct TypingIndicator: View {
    @State private var animationPhase = 0

    let timer = Timer.publish(every: 0.3, on: .main, in: .common).autoconnect()

    var body: some View {
        HStack(spacing: 4) {
            ForEach(0..<3, id: \.self) { index in
                Circle()
                    .fill(Color.white.opacity(0.5))
                    .frame(width: 8, height: 8)
                    .offset(y: animationPhase == index ? -4 : 0)
                    .animation(.easeInOut(duration: 0.3), value: animationPhase)
            }
        }
        .onReceive(timer) { _ in
            animationPhase = (animationPhase + 1) % 3
        }
    }
}

#Preview {
    TypingIndicator()
        .padding()
        .background(Color.black)
}
