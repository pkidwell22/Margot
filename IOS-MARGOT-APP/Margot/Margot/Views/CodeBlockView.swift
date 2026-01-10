import SwiftUI

struct CodeBlockView: View {
    let language: String?
    let code: String

    @State private var copied = false

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            // Header bar
            HStack {
                // Language badge
                if let lang = language, !lang.isEmpty {
                    Text(lang.lowercased())
                        .font(.system(size: 11, weight: .medium, design: .monospaced))
                        .foregroundColor(.white.opacity(0.4))
                        .padding(.leading, 12)
                }

                Spacer()

                // Copy button
                CopyButton(text: code, copied: $copied)
                    .padding(.trailing, 8)
                    .padding(.vertical, 6)
            }
            .background(Color.white.opacity(0.03))

            // Code content with horizontal scroll
            ScrollView(.horizontal, showsIndicators: true) {
                Text(SyntaxHighlighter.highlight(code, language: language))
                    .font(.system(size: 13, design: .monospaced))
                    .textSelection(.enabled)
                    .padding(14)
                    .frame(minWidth: 0, maxWidth: .infinity, alignment: .leading)
            }
        }
        .background(Color(red: 0.07, green: 0.07, blue: 0.07))
        .cornerRadius(8)
        .overlay(
            RoundedRectangle(cornerRadius: 8)
                .stroke(Color.white.opacity(0.08), lineWidth: 1)
        )
    }
}

struct CopyButton: View {
    let text: String
    @Binding var copied: Bool

    var body: some View {
        Button(action: copy) {
            HStack(spacing: 4) {
                Image(systemName: copied ? "checkmark" : "doc.on.doc")
                    .font(.system(size: 11, weight: .medium))
                if copied {
                    Text("Copied!")
                        .font(.system(size: 11, weight: .medium))
                }
            }
            .foregroundColor(copied ? .margotGreen : .white.opacity(0.5))
            .padding(.horizontal, 10)
            .padding(.vertical, 6)
            .background(Color.white.opacity(copied ? 0.1 : 0.05))
            .cornerRadius(6)
        }
    }

    private func copy() {
        UIPasteboard.general.string = text

        withAnimation(.easeInOut(duration: 0.15)) {
            copied = true
        }

        // Haptic feedback
        let generator = UIImpactFeedbackGenerator(style: .light)
        generator.impactOccurred()

        DispatchQueue.main.asyncAfter(deadline: .now() + 2) {
            withAnimation(.easeInOut(duration: 0.15)) {
                copied = false
            }
        }
    }
}

#Preview {
    ScrollView {
        VStack(spacing: 20) {
            CodeBlockView(language: "swift", code: """
            struct ContentView: View {
                @State private var count = 0

                var body: some View {
                    Button("Tap me: \\(count)") {
                        count += 1
                    }
                }
            }
            """)

            CodeBlockView(language: "python", code: """
            def fibonacci(n):
                if n <= 1:
                    return n
                return fibonacci(n-1) + fibonacci(n-2)

            # Print first 10 numbers
            for i in range(10):
                print(fibonacci(i))
            """)

            CodeBlockView(language: "json", code: """
            {
                "name": "Margot",
                "version": "2.0",
                "features": ["memory", "tools", "research"],
                "enabled": true
            }
            """)

            CodeBlockView(language: nil, code: "npm install @anthropic-ai/sdk")
        }
        .padding()
    }
    .background(Color.black)
}
