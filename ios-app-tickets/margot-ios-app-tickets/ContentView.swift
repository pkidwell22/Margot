import SwiftUI

struct ContentView: View {
    @EnvironmentObject var apiClient: APIClient

    var body: some View {
        ZStack {
            Color.black.ignoresSafeArea()

            if apiClient.isConnected {
                VStack {
                    Image(systemName: "checkmark.circle.fill")
                        .font(.system(size: 60))
                        .foregroundColor(.green)

                    Text("Connected to Margot")
                        .font(.title2)
                        .foregroundColor(.white)
                        .padding(.top)

                    Text(Constants.baseURL)
                        .font(.caption)
                        .foregroundColor(.gray)
                }
            } else {
                VStack(spacing: 16) {
                    ProgressView()
                        .tint(.white)

                    Text("Connecting...")
                        .foregroundColor(.white)

                    if let error = apiClient.connectionError {
                        Text(error)
                            .font(.caption)
                            .foregroundColor(.red)
                            .multilineTextAlignment(.center)
                            .padding()
                    }

                    Button("Retry") {
                        Task {
                            await apiClient.checkHealth()
                        }
                    }
                    .foregroundColor(.blue)
                    .padding(.top)
                }
            }
        }
    }
}

#Preview {
    ContentView()
        .environmentObject(APIClient.shared)
}
