import SwiftUI

struct SettingsView: View {
    var apiClient: APIClient
    @Bindable var viewModel: ChatViewModel
    @Environment(\.dismiss) private var dismiss
    @State private var showingClearConfirmation = false

    var body: some View {
        NavigationView {
            List {
                Section("Connection") {
                    HStack {
                        Text("Backend URL")
                        Spacer()
                        Text(Constants.baseURL)
                            .foregroundColor(.margotTextMuted)
                            .font(.caption)
                    }

                    HStack {
                        Text("Status")
                        Spacer()
                        HStack(spacing: 6) {
                            Circle()
                                .fill(apiClient.isConnected ? Color.margotGreen : Color.red)
                                .frame(width: 8, height: 8)
                            Text(apiClient.isConnected ? "Connected" : "Disconnected")
                                .foregroundColor(.margotTextMuted)
                        }
                    }
                }

                Section {
                    Toggle("Extended Thinking", isOn: $viewModel.enableReasoning)
                    Toggle("Deep Research", isOn: $viewModel.useDeepResearch)
                    Toggle("Video Generation", isOn: $viewModel.useVeo)
                    Toggle("Coding Mode", isOn: $viewModel.useCodingMode)
                    Toggle("Nano Banana", isOn: $viewModel.useNanoBanana)
                } header: {
                    Text("Features")
                } footer: {
                    Text("Toggle features to customize Margot's capabilities for your conversation.")
                        .foregroundColor(.margotTextMuted)
                }

                Section("Conversation") {
                    Button(role: .destructive) {
                        showingClearConfirmation = true
                    } label: {
                        HStack {
                            Image(systemName: "trash")
                            Text("Clear Conversation")
                        }
                    }
                }

                Section("About") {
                    HStack {
                        Text("App Name")
                        Spacer()
                        Text(Constants.appName)
                            .foregroundColor(.margotTextMuted)
                    }

                    HStack {
                        Text("User ID")
                        Spacer()
                        Text(Constants.defaultUserId)
                            .foregroundColor(.margotTextMuted)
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
                    .foregroundColor(.margotGreen)
                }
            }
            .confirmationDialog(
                "Clear Conversation",
                isPresented: $showingClearConfirmation,
                titleVisibility: .visible
            ) {
                Button("Clear", role: .destructive) {
                    viewModel.clearConversation()
                    dismiss()
                }
                Button("Cancel", role: .cancel) {}
            } message: {
                Text("This will delete all messages in the current conversation.")
            }
        }
        .preferredColorScheme(.dark)
    }
}

#Preview {
    SettingsView(apiClient: APIClient.shared, viewModel: ChatViewModel())
}
