import SwiftUI

struct TypingIndicator: View {
    @State private var isVisible = true

    let timer = Timer.publish(every: 0.5, on: .main, in: .common).autoconnect()

    var body: some View {
        HStack(spacing: 3) {
            ForEach(0..<3, id: \.self) { _ in
                Circle()
                    .fill(Color.white.opacity(isVisible ? 0.5 : 0.2))
                    .frame(width: 4, height: 4)
            }
        }
        .animation(.easeInOut(duration: 0.3), value: isVisible)
        .onReceive(timer) { _ in
            isVisible.toggle()
        }
    }
}

#Preview {
    TypingIndicator()
        .padding()
        .background(Color.black)
}
