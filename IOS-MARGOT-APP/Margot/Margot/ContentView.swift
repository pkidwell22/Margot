import SwiftUI

struct ContentView: View {
    var apiClient: APIClient

    var body: some View {
        Group {
            if apiClient.isConnected {
                ChatView(apiClient: apiClient)
            } else {
                ConnectionView(apiClient: apiClient)
            }
        }
        .preferredColorScheme(.dark)
    }
}

struct ConnectionView: View {
    var apiClient: APIClient

    var body: some View {
        ZStack {
            Color.margotBackground.ignoresSafeArea()

            VStack(spacing: 20) {
                ProgressView()
                    .scaleEffect(1.5)
                    .tint(.margotGreen)

                Text("Connecting to Margot...")
                    .font(.headline)
                    .foregroundColor(.margotText)

                Text(Constants.baseURL)
                    .font(.caption)
                    .foregroundColor(.margotTextMuted)

                if let error = apiClient.connectionError {
                    Text(error)
                        .font(.caption)
                        .foregroundColor(.red)
                        .multilineTextAlignment(.center)
                        .padding()
                }

                Button("Retry") {
                    Task {
                        _ = await apiClient.checkHealth()
                    }
                }
                .buttonStyle(.bordered)
                .tint(.margotGreen)
            }
            .padding()
        }
    }
}

#Preview {
    ContentView(apiClient: APIClient.shared)
}
