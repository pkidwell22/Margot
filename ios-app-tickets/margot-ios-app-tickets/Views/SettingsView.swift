import SwiftUI

struct SettingsView: View {
    @EnvironmentObject var apiClient: APIClient
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        NavigationView {
            List {
                Section("Connection") {
                    HStack {
                        Text("Backend URL")
                        Spacer()
                        Text(Constants.baseURL)
                            .foregroundColor(.gray)
                            .font(.caption)
                    }

                    HStack {
                        Text("Status")
                        Spacer()
                        HStack(spacing: 6) {
                            Circle()
                                .fill(apiClient.isConnected ? .green : .red)
                                .frame(width: 8, height: 8)
                            Text(apiClient.isConnected ? "Connected" : "Disconnected")
                                .foregroundColor(.gray)
                        }
                    }
                }

                Section("About") {
                    HStack {
                        Text("App Name")
                        Spacer()
                        Text(Constants.appName)
                            .foregroundColor(.gray)
                    }

                    HStack {
                        Text("User ID")
                        Spacer()
                        Text(Constants.defaultUserId)
                            .foregroundColor(.gray)
                    }
                }
            }
            .navigationTitle("Settings")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .navigationBarTrailing) {
                    Button("Done") {
                        dismiss()
                    }
                }
            }
        }
        .preferredColorScheme(.dark)
    }
}

#Preview {
    SettingsView()
        .environmentObject(APIClient.shared)
}
