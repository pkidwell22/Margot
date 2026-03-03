import SwiftUI

// MARK: - Models

struct ScheduledTask: Identifiable, Codable {
    let id: String
    let name: String
    let description: String?
    let scheduleMode: String
    let scheduleDisplay: String
    let status: TaskStatus
    let isRunning: Bool
    let prompt: String?
    let timezone: String?
    let timeOfDay: String?
    let dayOfWeek: Int?
    let dayOfMonth: Int?
    let intervalMinutes: Int?
    let lastRunAt: String?
    let lastRunStatus: String?
    let lastRunSummary: String?
    let lastError: String?
    let nextRunAt: String?
    let runCount: Int
    let errorCount: Int
    let consecutiveErrors: Int
    let notifyOnFailure: Bool
    let notifyOnSuccess: Bool
    // V2 fields
    let executionPreset: String?
    let continuationEnabled: Bool?
    let maxTotalRuntimeSeconds: Int?
    let runtimeNeedsUpgrade: Bool?
    let createdAt: String?
    let updatedAt: String?
    var executions: [TaskExecution]?

    enum CodingKeys: String, CodingKey {
        case id, name, description, prompt, timezone, status, executions
        case scheduleMode = "schedule_mode"
        case scheduleDisplay = "schedule_display"
        case isRunning = "is_running"
        case timeOfDay = "time_of_day"
        case dayOfWeek = "day_of_week"
        case dayOfMonth = "day_of_month"
        case intervalMinutes = "interval_minutes"
        case lastRunAt = "last_run_at"
        case lastRunStatus = "last_run_status"
        case lastRunSummary = "last_run_summary"
        case lastError = "last_error"
        case nextRunAt = "next_run_at"
        case runCount = "run_count"
        case errorCount = "error_count"
        case consecutiveErrors = "consecutive_errors"
        case notifyOnFailure = "notify_on_failure"
        case notifyOnSuccess = "notify_on_success"
        case executionPreset = "execution_preset"
        case continuationEnabled = "continuation_enabled"
        case maxTotalRuntimeSeconds = "max_total_runtime_seconds"
        case runtimeNeedsUpgrade = "runtime_needs_upgrade"
        case createdAt = "created_at"
        case updatedAt = "updated_at"
    }

    enum TaskStatus: String, Codable {
        case active, paused, failed, completed

        var color: Color {
            switch self {
            case .active: return Color(hex: "22c55e")
            case .paused: return Color(hex: "f59e0b")
            case .failed: return Color(hex: "dc2626")
            case .completed: return Color(hex: "6b7280")
            }
        }

        var label: String { rawValue.capitalized }
    }
}

struct TaskExecution: Identifiable, Codable {
    let id: String
    let taskId: String
    let status: String
    let summary: String?
    let error: String?
    let toolCalls: Int
    let iterations: Int
    let durationMs: Int?
    let runDiagnostics: RunDiagnostics?
    // V2 fields
    let sliceCount: Int?
    let continuationCount: Int?
    let maxRuntimeReached: Bool?
    let startedAt: String?
    let completedAt: String?

    enum CodingKeys: String, CodingKey {
        case id, status, summary, error, iterations
        case taskId = "task_id"
        case toolCalls = "tool_calls"
        case durationMs = "duration_ms"
        case runDiagnostics = "run_diagnostics"
        case sliceCount = "slice_count"
        case continuationCount = "continuation_count"
        case maxRuntimeReached = "max_runtime_reached"
        case startedAt = "started_at"
        case completedAt = "completed_at"
    }
}

struct RunDiagnostics: Codable {
    let executionId: String?
    let status: String?
    let durationMs: Int?
    let toolCalls: Int?
    let iterations: Int?
    let taskTags: [String]?
    let autoDerivedTags: [String]?
    let injectedSkills: [String]?
    let availableSkills: [String]?
    let skillContextChars: Int?

    enum CodingKeys: String, CodingKey {
        case executionId = "execution_id"
        case status
        case durationMs = "duration_ms"
        case toolCalls = "tool_calls"
        case iterations
        case taskTags = "task_tags"
        case autoDerivedTags = "auto_derived_tags"
        case injectedSkills = "injected_skills"
        case availableSkills = "available_skills"
        case skillContextChars = "skill_context_chars"
    }
}

struct ScheduledTaskListResponse: Codable {
    let tasks: [ScheduledTask]
    let total: Int
    let counts: TaskCounts

    struct TaskCounts: Codable {
        let active: Int
        let paused: Int
        let failed: Int
        let completed: Int
    }
}

struct CreateTaskRequest: Codable {
    let name: String
    var description: String?
    let scheduleMode: String
    var dueAt: String?
    var timeOfDay: String?
    var dayOfWeek: Int?
    var dayOfMonth: Int?
    var intervalMinutes: Int?
    let prompt: String
    var executionPreset: String = "standard"
    var notifyOnFailure: Bool = true
    var notifyOnSuccess: Bool = false
    var tags: [String]?

    enum CodingKeys: String, CodingKey {
        case name, description, prompt, tags
        case scheduleMode = "schedule_mode"
        case dueAt = "due_at"
        case timeOfDay = "time_of_day"
        case dayOfWeek = "day_of_week"
        case dayOfMonth = "day_of_month"
        case intervalMinutes = "interval_minutes"
        case executionPreset = "execution_preset"
        case notifyOnFailure = "notify_on_failure"
        case notifyOnSuccess = "notify_on_success"
    }
}

struct UpdateTaskRequest: Codable {
    var executionPreset: String?
    var tags: [String]?

    enum CodingKeys: String, CodingKey {
        case executionPreset = "execution_preset"
        case tags
    }
}

// MARK: - Main View

struct ScheduledTasksView: View {
    @Environment(\.dismiss) private var dismiss
    @State private var tasks: [ScheduledTask] = []
    @State private var counts = ScheduledTaskListResponse.TaskCounts(active: 0, paused: 0, failed: 0, completed: 0)
    @State private var searchText = ""
    @State private var isLoading = true
    @State private var showCreateSheet = false
    @State private var selectedTask: ScheduledTask?

    /// Optional task ID to auto-select when opened from a notification.
    var highlightTaskId: String?

    private var filteredTasks: [ScheduledTask] {
        if searchText.isEmpty { return tasks }
        return tasks.filter {
            $0.name.localizedCaseInsensitiveContains(searchText) ||
            ($0.description ?? "").localizedCaseInsensitiveContains(searchText)
        }
    }

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(spacing: 0) {
                    // Stats row
                    HStack(spacing: 20) {
                        StatPill(count: counts.active, label: "Active", color: Color(hex: "22c55e"))
                        StatPill(count: counts.paused, label: "Paused", color: Color(hex: "f59e0b"))
                        StatPill(count: counts.failed, label: "Failed", color: Color(hex: "dc2626"))
                        Spacer()
                    }
                    .padding(.horizontal, 16)
                    .padding(.top, 12)
                    .padding(.bottom, 16)

                    // Search
                    HStack(spacing: 8) {
                        Image(systemName: "magnifyingglass")
                            .font(.system(size: 14))
                            .foregroundStyle(.white.opacity(0.3))
                        TextField("Search tasks...", text: $searchText)
                            .font(.custom("BricolageGrotesque-Regular", size: 15))
                            .foregroundStyle(.white.opacity(Constants.UI.textPrimary))
                    }
                    .padding(.horizontal, 14)
                    .padding(.vertical, 10)
                    .background(Color.white.opacity(0.04))
                    .clipShape(RoundedRectangle(cornerRadius: 10))
                    .overlay(
                        RoundedRectangle(cornerRadius: 10)
                            .strokeBorder(Color.white.opacity(0.08), lineWidth: 1)
                    )
                    .padding(.horizontal, 16)
                    .padding(.bottom, 16)

                    // Task cards
                    if isLoading {
                        ProgressView()
                            .tint(.white.opacity(0.5))
                            .padding(.top, 40)
                    } else if filteredTasks.isEmpty {
                        VStack(spacing: 8) {
                            Image(systemName: tasks.isEmpty ? "clock.badge.questionmark" : "magnifyingglass")
                                .font(.system(size: 28))
                                .foregroundStyle(.white.opacity(0.3))
                            Text(tasks.isEmpty ? "No scheduled tasks yet" : "No tasks match your search")
                                .font(.custom("BricolageGrotesque-Regular", size: 14))
                                .foregroundStyle(.white.opacity(0.4))
                        }
                        .padding(.top, 40)
                    } else {
                        LazyVStack(spacing: 10) {
                            ForEach(filteredTasks) { task in
                                TaskCard(task: task)
                                    .onTapGesture { selectedTask = task }
                                    .contextMenu {
                                        if task.status == .active {
                                            Button { Task { await pauseTask(task) } } label: {
                                                Label("Pause", systemImage: "pause.circle")
                                            }
                                        } else if task.status == .paused || task.status == .failed {
                                            Button { Task { await resumeTask(task) } } label: {
                                                Label("Resume", systemImage: "play.circle")
                                            }
                                        }

                                        if task.isRunning {
                                            Button(role: .destructive) { Task { await stopRun(task) } } label: {
                                                Label("Stop Run", systemImage: "stop.circle")
                                            }
                                        } else {
                                            Button { Task { await runNow(task) } } label: {
                                                Label("Run Now", systemImage: "play.fill")
                                            }
                                        }

                                        Divider()

                                        Button(role: .destructive) { Task { await deleteTask(task) } } label: {
                                            Label("Delete", systemImage: "trash")
                                        }
                                    }
                                    .swipeActions(edge: .leading, allowsFullSwipe: false) {
                                        if task.isRunning {
                                            Button { Task { await stopRun(task) } } label: {
                                                Label("Stop Run", systemImage: "stop.circle")
                                            }
                                            .tint(Color(hex: "ef4444"))
                                        }
                                    }
                                    .swipeActions(edge: .trailing, allowsFullSwipe: false) {
                                        Button(role: .destructive) { Task { await deleteTask(task) } } label: {
                                            Label("Delete", systemImage: "trash")
                                        }

                                        if task.status == .active {
                                            Button { Task { await pauseTask(task) } } label: {
                                                Label("Pause", systemImage: "pause.circle")
                                            }
                                            .tint(Color(hex: "f59e0b"))
                                        } else if task.status == .paused || task.status == .failed {
                                            Button { Task { await resumeTask(task) } } label: {
                                                Label("Resume", systemImage: "play.circle")
                                            }
                                            .tint(Color(hex: "22c55e"))
                                        }
                                    }
                            }
                        }
                        .padding(.horizontal, 16)
                        .padding(.bottom, 24)
                    }
                }
            }
            .background(Constants.UI.backgroundMain)
            .navigationTitle("Scheduled Tasks")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .topBarLeading) {
                    Button(action: { dismiss() }) {
                        Image(systemName: "chevron.left")
                            .font(.system(size: 16, weight: .medium))
                            .foregroundStyle(.white.opacity(0.7))
                    }
                }
                ToolbarItem(placement: .topBarTrailing) {
                    Button(action: { showCreateSheet = true }) {
                        Image(systemName: "plus")
                            .font(.system(size: 16, weight: .medium))
                            .foregroundStyle(.white.opacity(0.7))
                    }
                }
            }
            .toolbarBackground(Constants.UI.backgroundMain, for: .navigationBar)
            .toolbarBackground(.visible, for: .navigationBar)
            .toolbarColorScheme(.dark, for: .navigationBar)
        }
        .task {
            await loadTasks()
            if let highlightTaskId,
               let match = tasks.first(where: { $0.id == highlightTaskId }) {
                selectedTask = match
            }
        }
        .refreshable { await loadTasks() }
        .sheet(isPresented: $showCreateSheet) {
            CreateTaskSheet(onCreated: { Task { await loadTasks() } })
        }
        .sheet(item: $selectedTask) { task in
            TaskDetailView(task: task, onAction: { Task { await loadTasks() } })
        }
    }

    // MARK: - API

    private func loadTasks() async {
        do {
            let response = try await APIClient.shared.fetchScheduledTasks()
            await MainActor.run {
                tasks = response.tasks
                counts = response.counts
                isLoading = false
            }
        } catch {
            print("[TASKS] Failed to load: \(error)")
            await MainActor.run { isLoading = false }
        }
    }

    private func pauseTask(_ task: ScheduledTask) async {
        _ = try? await APIClient.shared.pauseScheduledTask(id: task.id)
        await loadTasks()
    }

    private func resumeTask(_ task: ScheduledTask) async {
        _ = try? await APIClient.shared.resumeScheduledTask(id: task.id)
        await loadTasks()
    }

    private func runNow(_ task: ScheduledTask) async {
        _ = try? await APIClient.shared.runScheduledTask(id: task.id)
        await loadTasks()
    }

    private func stopRun(_ task: ScheduledTask) async {
        _ = try? await APIClient.shared.stopScheduledTask(id: task.id)
        await loadTasks()
    }

    private func deleteTask(_ task: ScheduledTask) async {
        try? await APIClient.shared.deleteScheduledTask(id: task.id)
        await loadTasks()
    }
}

// MARK: - Subviews

private struct StatPill: View {
    let count: Int
    let label: String
    let color: Color

    var body: some View {
        HStack(spacing: 4) {
            Text("\(count)")
                .font(.custom("BricolageGrotesque-SemiBold", size: 14))
                .foregroundStyle(color)
            Text(label)
                .font(.custom("BricolageGrotesque-Regular", size: 12))
                .foregroundStyle(.white.opacity(0.5))
        }
    }
}

private struct TaskCard: View {
    let task: ScheduledTask

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack(alignment: .top) {
                HStack(spacing: 6) {
                    if task.isRunning {
                        Circle()
                            .fill(Color(hex: "22c55e"))
                            .frame(width: 6, height: 6)
                    }
                    Text(task.name)
                        .font(.custom("BricolageGrotesque-Medium", size: 15))
                        .foregroundStyle(.white.opacity(0.9))
                        .lineLimit(1)
                }
                Spacer()
                Text(task.status.label)
                    .font(.custom("BricolageGrotesque-Medium", size: 12))
                    .foregroundStyle(task.status.color)
            }

            if let desc = task.description, !desc.isEmpty {
                Text(desc)
                    .font(.custom("BricolageGrotesque-Regular", size: 13))
                    .foregroundStyle(.white.opacity(0.4))
                    .lineLimit(1)
            }

            HStack {
                Text(task.scheduleDisplay)
                    .font(.custom("BricolageGrotesque-Regular", size: 12))
                    .foregroundStyle(.white.opacity(0.5))
                Spacer()
                if let lastRun = task.lastRunAt {
                    Text(formatRelative(lastRun))
                        .font(.custom("BricolageGrotesque-Regular", size: 12))
                        .foregroundStyle(.white.opacity(0.35))
                }
            }

            // Labels
            HStack(spacing: 6) {
                Text((task.executionPreset ?? "short").uppercased())
                if task.continuationEnabled == true {
                    Text("|")
                    Text("CONTINUATION")
                }
                if task.runtimeNeedsUpgrade == true {
                    Text("|")
                    Text("TIMEOUT RISK")
                }
            }
            .font(.custom("BricolageGrotesque-SemiBold", size: 9))
            .foregroundStyle(.white)
        }
        .padding(16)
        .background(Color.white.opacity(0.03))
        .clipShape(RoundedRectangle(cornerRadius: 12))
        .overlay(
            RoundedRectangle(cornerRadius: 12)
                .strokeBorder(Color.white.opacity(0.06), lineWidth: 1)
        )
    }
}

// MARK: - Create Task Sheet

struct CreateTaskSheet: View {
    @Environment(\.dismiss) private var dismiss
    let onCreated: () -> Void

    @State private var name = ""
    @State private var description = ""
    @State private var scheduleMode = "daily"
    @State private var timeOfDay = Date()
    @State private var dayOfWeek = 0
    @State private var dayOfMonth = 1
    @State private var intervalMinutes = 60
    @State private var dueAt = Date()
    @State private var prompt = ""
    @State private var executionPreset = "standard"
    @State private var notifyOnFailure = true
    @State private var notifyOnSuccess = false
    @State private var tagsInput = ""
    @State private var isSubmitting = false
    @State private var errorMessage: String?

    private typealias PresetOption = (value: String, label: String, duration: String, desc: String)

    private let scheduleModes = ["once", "daily", "weekly", "monthly", "interval"]
    private let dayNames = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    private let presetOptions: [PresetOption] = [
        ("short", "Short", "~2 min", "Quick tasks, no continuation"),
        ("standard", "Standard", "10-30 min", "Most tasks with auto-continuation"),
        ("long", "Long", "30 min-2 hr", "Complex workflows and research"),
        ("extended", "Extended", "1-24 hr", "Maximum limits for long operations"),
    ]

    var body: some View {
        NavigationStack {
            Form {
                Section("Details") {
                    TextField("Task name", text: $name)
                    TextField("Description (optional)", text: $description)
                }

                Section("Schedule") {
                    Picker("Mode", selection: $scheduleMode) {
                        ForEach(scheduleModes, id: \.self) { mode in
                            Text(mode.capitalized).tag(mode)
                        }
                    }

                    if scheduleMode == "once" {
                        DatePicker("Date & Time", selection: $dueAt)
                    }

                    if ["daily", "weekly", "monthly"].contains(scheduleMode) {
                        DatePicker("Time", selection: $timeOfDay, displayedComponents: .hourAndMinute)
                    }

                    if scheduleMode == "weekly" {
                        Picker("Day", selection: $dayOfWeek) {
                            ForEach(0..<7) { i in
                                Text(dayNames[i]).tag(i)
                            }
                        }
                    }

                    if scheduleMode == "monthly" {
                        Picker("Day of Month", selection: $dayOfMonth) {
                            ForEach(1...28, id: \.self) { day in
                                Text("\(day)").tag(day)
                            }
                        }
                    }

                    if scheduleMode == "interval" {
                        HStack {
                            Text("Every")
                            TextField("60", value: $intervalMinutes, format: .number)
                                .keyboardType(.numberPad)
                                .frame(width: 60)
                            Text("minutes")
                        }
                    }
                }

                Section("Prompt") {
                    TextEditor(text: $prompt)
                        .frame(minHeight: 100)
                }

                Section("Tags (optional)") {
                    TextField("newsletter, firecrawl", text: $tagsInput)
                        .autocapitalization(.none)
                }

                executionPresetSection

                Section("Notifications") {
                    Toggle("Notify on failure", isOn: $notifyOnFailure)
                    Toggle("Notify on success", isOn: $notifyOnSuccess)
                }

                if let error = errorMessage {
                    Section {
                        Text(error)
                            .foregroundStyle(.red)
                            .font(.caption)
                    }
                }
            }
            .navigationTitle("New Task")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button("Cancel") { dismiss() }
                }
                ToolbarItem(placement: .confirmationAction) {
                    Button(isSubmitting ? "Creating..." : "Create Task") { Task { await createTask() } }
                        .tint(.white.opacity(0.9))
                        .disabled(name.trimmingCharacters(in: .whitespaces).isEmpty || prompt.trimmingCharacters(in: .whitespaces).isEmpty || isSubmitting)
                }
            }
        }
    }

    @ViewBuilder
    private var executionPresetSection: some View {
        Section("Execution Preset") {
            ScrollView(.horizontal, showsIndicators: false) {
                HStack(spacing: 8) {
                    ForEach(presetOptions, id: \.value) { preset in
                        presetCard(for: preset)
                    }
                }
                .padding(.vertical, 4)
            }
        }
    }

    @ViewBuilder
    private func presetCard(for preset: PresetOption) -> some View {
        let isSelected = executionPreset == preset.value

        Button {
            executionPreset = preset.value
        } label: {
            VStack(alignment: .leading, spacing: 4) {
                Text(preset.label)
                    .font(.custom("BricolageGrotesque-SemiBold", size: 14))
                Text(preset.duration)
                    .font(.custom("BricolageGrotesque-Regular", size: 11))
                    .foregroundStyle(.white.opacity(0.75))
                Text(preset.desc)
                    .font(.custom("BricolageGrotesque-Regular", size: 11))
                    .foregroundStyle(.white.opacity(0.65))
                    .lineLimit(2)
                    .multilineTextAlignment(.leading)
                    .frame(maxWidth: .infinity, alignment: .leading)
            }
            .foregroundStyle(.white)
            .frame(minWidth: 150, maxWidth: 150, minHeight: 92, alignment: .topLeading)
            .padding(10)
            .background(Color.white.opacity(0.04))
            .clipShape(RoundedRectangle(cornerRadius: 10))
            .overlay(
                RoundedRectangle(cornerRadius: 10)
                    .strokeBorder(
                        isSelected ? Color.white : Color.white.opacity(0.12),
                        lineWidth: isSelected ? 1.2 : 1
                    )
            )
        }
        .buttonStyle(.plain)
    }

    private func createTask() async {
        isSubmitting = true
        errorMessage = nil

        let formatter = DateFormatter()
        formatter.dateFormat = "HH:mm"
        let todString = formatter.string(from: timeOfDay)

        var request = CreateTaskRequest(
            name: name.trimmingCharacters(in: .whitespaces),
            description: description.isEmpty ? nil : description,
            scheduleMode: scheduleMode,
            prompt: prompt.trimmingCharacters(in: .whitespaces),
            executionPreset: executionPreset,
            notifyOnFailure: notifyOnFailure,
            notifyOnSuccess: notifyOnSuccess
        )

        let normalizedTags = Set(
            tagsInput.split(separator: ",")
                .map { $0.trimmingCharacters(in: .whitespaces).lowercased() }
                .filter { !$0.isEmpty }
        )
        if !normalizedTags.isEmpty {
            request.tags = Array(normalizedTags).sorted()
        }

        switch scheduleMode {
        case "once":
            let isoFormatter = ISO8601DateFormatter()
            request.dueAt = isoFormatter.string(from: dueAt)
        case "daily":
            request.timeOfDay = todString
        case "weekly":
            request.timeOfDay = todString
            request.dayOfWeek = dayOfWeek
        case "monthly":
            request.timeOfDay = todString
            request.dayOfMonth = dayOfMonth
        case "interval":
            request.intervalMinutes = intervalMinutes
        default:
            break
        }

        do {
            _ = try await APIClient.shared.createScheduledTask(request)
            onCreated()
            dismiss()
        } catch {
            errorMessage = error.localizedDescription
        }
        isSubmitting = false
    }
}

// MARK: - Task Detail View

struct TaskDetailView: View {
    let task: ScheduledTask
    let onAction: () -> Void
    @Environment(\.dismiss) private var dismiss
    @State private var detail: ScheduledTask?
    @State private var isLoading = true
    @State private var isUpgrading = false

    private var effective: ScheduledTask { detail ?? task }

    private var presetDisplayText: String {
        let name = (effective.executionPreset ?? "short").capitalized
        let suffix = (effective.continuationEnabled ?? false) ? " (continuation)" : ""
        return name + suffix
    }

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: 16) {
                    // Info section
                    VStack(alignment: .leading, spacing: 8) {
                        if let desc = task.description, !desc.isEmpty {
                            Text(desc)
                                .font(.custom("BricolageGrotesque-Regular", size: 14))
                                .foregroundStyle(.white.opacity(0.5))
                        }

                        InfoRow(label: "Schedule", value: task.scheduleDisplay)
                        InfoRow(label: "Status", value: effective.status.label, valueColor: effective.status.color)

                        HStack {
                            Text("Preset")
                                .font(.custom("BricolageGrotesque-Regular", size: 12))
                                .foregroundStyle(.white.opacity(0.4))
                            Spacer()
                            Text(presetDisplayText)
                                .font(.custom("BricolageGrotesque-Regular", size: 13))
                                .foregroundStyle(.white.opacity(0.7))
                            if effective.runtimeNeedsUpgrade == true {
                                Text("UPGRADE")
                                    .font(.custom("BricolageGrotesque-SemiBold", size: 9))
                                    .foregroundStyle(Color(hex: "f59e0b"))
                                    .padding(.horizontal, 5)
                                    .padding(.vertical, 2)
                                    .background(Color(hex: "f59e0b").opacity(0.15))
                                    .clipShape(RoundedRectangle(cornerRadius: 3))
                            }
                        }

                        InfoRow(label: "Runs", value: "\(task.runCount) (\(task.errorCount) errors)")

                        if let error = effective.lastError, !error.isEmpty {
                            InfoRow(label: "Last Error", value: error, valueColor: Color(hex: "dc2626"))
                        }

                        // Timeout recovery card
                        if effective.runtimeNeedsUpgrade == true && effective.lastError != nil {
                            timeoutRecoveryCard
                        }

                        if let prompt = task.prompt {
                            VStack(alignment: .leading, spacing: 4) {
                                Text("Prompt")
                                    .font(.custom("BricolageGrotesque-Regular", size: 12))
                                    .foregroundStyle(.white.opacity(0.4))
                                Text(prompt)
                                    .font(.custom("BricolageGrotesque-Regular", size: 13))
                                    .foregroundStyle(.white.opacity(0.7))
                                    .lineLimit(5)
                            }
                        }
                    }
                    .padding(16)
                    .background(Color.white.opacity(0.03))
                    .clipShape(RoundedRectangle(cornerRadius: 12))

                    // Actions
                    HStack(spacing: 12) {
                        if task.status == .active {
                            ActionButton(title: "Pause", icon: "pause.circle", color: Color(hex: "f59e0b")) {
                                Task {
                                    _ = try? await APIClient.shared.pauseScheduledTask(id: task.id)
                                    onAction()
                                    dismiss()
                                }
                            }
                        } else if task.status == .paused || task.status == .failed {
                            ActionButton(title: "Resume", icon: "play.circle", color: Color(hex: "22c55e")) {
                                Task {
                                    _ = try? await APIClient.shared.resumeScheduledTask(id: task.id)
                                    onAction()
                                    dismiss()
                                }
                            }
                        }

                        if effective.isRunning {
                            ActionButton(title: "Stop Run", icon: "stop.circle", color: Color(hex: "ef4444")) {
                                Task {
                                    _ = try? await APIClient.shared.stopScheduledTask(id: task.id)
                                    onAction()
                                }
                            }
                        } else {
                            ActionButton(title: "Run Now", icon: "play.fill", color: .white.opacity(0.7)) {
                                Task {
                                    _ = try? await APIClient.shared.runScheduledTask(id: task.id)
                                    onAction()
                                }
                            }
                        }

                        ActionButton(title: "Delete", icon: "trash", color: Color(hex: "dc2626")) {
                            Task {
                                try? await APIClient.shared.deleteScheduledTask(id: task.id)
                                onAction()
                                dismiss()
                            }
                        }
                    }

                    // Execution history
                    VStack(alignment: .leading, spacing: 12) {
                        Text("EXECUTION HISTORY")
                            .font(.custom("BricolageGrotesque-SemiBold", size: 12))
                            .foregroundStyle(.white.opacity(0.4))
                            .tracking(0.5)

                        if isLoading {
                            ProgressView()
                                .tint(.white.opacity(0.3))
                        } else if let executions = detail?.executions, !executions.isEmpty {
                            ForEach(executions) { exec in
                                ExecutionRow(execution: exec)
                            }
                        } else {
                            Text("No executions yet")
                                .font(.custom("BricolageGrotesque-Regular", size: 13))
                                .foregroundStyle(.white.opacity(0.3))
                        }
                    }
                }
                .padding(16)
            }
            .background(Constants.UI.backgroundMain)
            .navigationTitle(task.name)
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .confirmationAction) {
                    Button("Done") { dismiss() }
                }
            }
            .toolbarBackground(Constants.UI.backgroundMain, for: .navigationBar)
            .toolbarBackground(.visible, for: .navigationBar)
            .toolbarColorScheme(.dark, for: .navigationBar)
        }
        .task { await loadDetail() }
    }

    @ViewBuilder
    private var timeoutRecoveryCard: some View {
        let amberColor = Color(hex: "f59e0b")
        let greenColor = Color(hex: "22c55e")
        let presets = ["standard", "long", "extended"].filter { $0 != effective.executionPreset }

        VStack(alignment: .leading, spacing: 10) {
            HStack(alignment: .top, spacing: 8) {
                Image(systemName: "exclamationmark.triangle.fill")
                    .font(.system(size: 14))
                    .foregroundStyle(amberColor)
                Text("This task may be timing out. Consider upgrading the runtime preset.")
                    .font(.custom("BricolageGrotesque-Regular", size: 13))
                    .foregroundStyle(amberColor)
            }

            HStack(spacing: 8) {
                ForEach(presets, id: \.self) { preset in
                    Button {
                        Task { await upgradePreset(preset) }
                    } label: {
                        Text("Set \(preset.capitalized)")
                            .font(.custom("BricolageGrotesque-Medium", size: 12))
                            .foregroundStyle(amberColor)
                            .padding(.horizontal, 10)
                            .padding(.vertical, 6)
                            .background(amberColor.opacity(0.12))
                            .clipShape(RoundedRectangle(cornerRadius: 6))
                            .overlay(
                                RoundedRectangle(cornerRadius: 6)
                                    .strokeBorder(amberColor.opacity(0.3), lineWidth: 1)
                            )
                    }
                    .disabled(isUpgrading)
                }

                if effective.status == .failed || effective.status == .paused {
                    Button {
                        Task { await upgradeAndResume("standard") }
                    } label: {
                        Text("Upgrade & Resume")
                            .font(.custom("BricolageGrotesque-Medium", size: 12))
                            .foregroundStyle(greenColor)
                            .padding(.horizontal, 10)
                            .padding(.vertical, 6)
                            .background(greenColor.opacity(0.12))
                            .clipShape(RoundedRectangle(cornerRadius: 6))
                            .overlay(
                                RoundedRectangle(cornerRadius: 6)
                                    .strokeBorder(greenColor.opacity(0.3), lineWidth: 1)
                            )
                    }
                    .disabled(isUpgrading)
                }
            }
        }
        .padding(12)
        .background(amberColor.opacity(0.06))
        .clipShape(RoundedRectangle(cornerRadius: 8))
        .overlay(
            RoundedRectangle(cornerRadius: 8)
                .strokeBorder(amberColor.opacity(0.2), lineWidth: 1)
        )
    }

    private func loadDetail() async {
        do {
            let data = try await APIClient.shared.getScheduledTask(id: task.id)
            await MainActor.run {
                detail = data
                isLoading = false
            }
        } catch {
            await MainActor.run {
                detail = task
                isLoading = false
            }
        }
    }

    private func upgradePreset(_ preset: String) async {
        isUpgrading = true
        do {
            _ = try await APIClient.shared.updateScheduledTask(id: task.id, updates: UpdateTaskRequest(executionPreset: preset))
            let refreshed = try await APIClient.shared.getScheduledTask(id: task.id)
            await MainActor.run { detail = refreshed }
            onAction()
        } catch {
            print("[TASKS] Upgrade failed: \(error)")
        }
        isUpgrading = false
    }

    private func upgradeAndResume(_ preset: String) async {
        isUpgrading = true
        do {
            _ = try await APIClient.shared.updateScheduledTask(id: task.id, updates: UpdateTaskRequest(executionPreset: preset))
            _ = try? await APIClient.shared.resumeScheduledTask(id: task.id)
            let refreshed = try await APIClient.shared.getScheduledTask(id: task.id)
            await MainActor.run { detail = refreshed }
            onAction()
        } catch {
            print("[TASKS] Upgrade+resume failed: \(error)")
        }
        isUpgrading = false
    }
}

private struct InfoRow: View {
    let label: String
    let value: String
    var valueColor: Color = .white.opacity(0.7)

    var body: some View {
        HStack {
            Text(label)
                .font(.custom("BricolageGrotesque-Regular", size: 12))
                .foregroundStyle(.white.opacity(0.4))
            Spacer()
            Text(value)
                .font(.custom("BricolageGrotesque-Regular", size: 13))
                .foregroundStyle(valueColor)
                .multilineTextAlignment(.trailing)
        }
    }
}

private struct ActionButton: View {
    let title: String
    let icon: String
    let color: Color
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            VStack(spacing: 4) {
                Image(systemName: icon)
                    .font(.system(size: 16))
                Text(title)
                    .font(.custom("BricolageGrotesque-Medium", size: 11))
            }
            .foregroundStyle(color)
            .frame(maxWidth: .infinity)
            .padding(.vertical, 12)
            .background(Color.white.opacity(0.03))
            .clipShape(RoundedRectangle(cornerRadius: 10))
            .overlay(
                RoundedRectangle(cornerRadius: 10)
                    .strokeBorder(Color.white.opacity(0.06), lineWidth: 1)
            )
        }
    }
}

private struct ExecutionRow: View {
    let execution: TaskExecution

    private func normalizedList(_ values: [String]?) -> [String] {
        guard let values else { return [] }
        var seen = Set<String>()
        var result: [String] = []
        for value in values {
            let normalized = value.trimmingCharacters(in: .whitespacesAndNewlines)
            guard !normalized.isEmpty else { continue }
            let key = normalized.lowercased()
            guard !seen.contains(key) else { continue }
            seen.insert(key)
            result.append(normalized)
        }
        return result
    }

    private var statusColor: Color {
        switch execution.status {
        case "ok": return Color(hex: "22c55e")
        case "timeout": return Color(hex: "f59e0b")
        case "cancelled": return Color(hex: "6b7280")
        default: return Color(hex: "dc2626")
        }
    }

    @ViewBuilder
    private func diagnosticsSection(
        diagnosticsPresent: Bool,
        executionId: String,
        status: String,
        durationMs: Int?,
        autoTags: [String],
        injectedSkills: [String]
    ) -> some View {
        if diagnosticsPresent {
            VStack(alignment: .leading, spacing: 4) {
                Text("Run Diagnostics")
                    .font(.custom("BricolageGrotesque-SemiBold", size: 11))
                    .foregroundStyle(Color(hex: "d5ffe4"))

                HStack {
                    Text("Execution ID")
                        .foregroundStyle(.white.opacity(0.55))
                    Spacer()
                    Text(executionId)
                        .foregroundStyle(.white.opacity(0.82))
                        .lineLimit(1)
                        .truncationMode(.middle)
                }

                HStack {
                    Text("Status")
                        .foregroundStyle(.white.opacity(0.55))
                    Spacer()
                    Text(status)
                        .foregroundStyle(.white.opacity(0.82))
                }

                HStack {
                    Text("Duration")
                        .foregroundStyle(.white.opacity(0.55))
                    Spacer()
                    Text(durationMs.map(formatDuration) ?? "—")
                        .foregroundStyle(.white.opacity(0.82))
                }

                if !autoTags.isEmpty {
                    HStack(alignment: .top) {
                        Text("Auto Tags")
                            .foregroundStyle(.white.opacity(0.55))
                        Spacer()
                        Text(autoTags.joined(separator: ", "))
                            .foregroundStyle(.white.opacity(0.82))
                            .multilineTextAlignment(.trailing)
                    }
                }

                if !injectedSkills.isEmpty {
                    HStack(alignment: .top) {
                        Text("Injected Skills")
                            .foregroundStyle(.white.opacity(0.55))
                        Spacer()
                        Text(injectedSkills.joined(separator: ", "))
                            .foregroundStyle(.white.opacity(0.82))
                            .multilineTextAlignment(.trailing)
                    }
                }
            }
            .font(.custom("BricolageGrotesque-Regular", size: 11))
            .padding(8)
            .background(Color(hex: "22c55e").opacity(0.08))
            .clipShape(RoundedRectangle(cornerRadius: 8))
            .overlay(
                RoundedRectangle(cornerRadius: 8)
                    .strokeBorder(Color(hex: "22c55e").opacity(0.18), lineWidth: 1)
            )
            .padding(.top, 2)
        }
    }

    var body: some View {
        let diagnostics = execution.runDiagnostics
        let diagnosticsPresent = diagnostics != nil
        let autoTags = normalizedList(diagnostics?.autoDerivedTags)
        let injectedSkills = normalizedList(diagnostics?.injectedSkills)
        let diagnosticsExecutionId = diagnostics?.executionId ?? execution.id
        let diagnosticsStatus = (diagnostics?.status ?? execution.status).uppercased()
        let diagnosticsDurationMs = diagnostics?.durationMs ?? execution.durationMs

        VStack(alignment: .leading, spacing: 6) {
            HStack {
                Text(execution.status.uppercased())
                    .font(.custom("BricolageGrotesque-SemiBold", size: 12))
                    .foregroundStyle(statusColor)

                if let ms = execution.durationMs {
                    Text(formatDuration(ms))
                        .font(.custom("BricolageGrotesque-Regular", size: 12))
                        .foregroundStyle(.white.opacity(0.4))
                }

                Spacer()

                if let started = execution.startedAt {
                    Text(formatRelative(started))
                        .font(.custom("BricolageGrotesque-Regular", size: 11))
                        .foregroundStyle(.white.opacity(0.3))
                }
            }

            if let summary = execution.summary, !summary.isEmpty {
                Text(summary)
                    .font(.custom("BricolageGrotesque-Regular", size: 12))
                    .foregroundStyle(.white.opacity(0.5))
                    .lineLimit(3)
            }

            if let error = execution.error, !error.isEmpty {
                Text(error)
                    .font(.custom("BricolageGrotesque-Regular", size: 12))
                    .foregroundStyle(Color(hex: "dc2626").opacity(0.8))
                    .lineLimit(2)
            }

            if execution.toolCalls > 0 || execution.iterations > 0 || (execution.sliceCount ?? 0) > 1 {
                HStack(spacing: 12) {
                    if execution.toolCalls > 0 {
                        Text("\(execution.toolCalls) tool calls")
                    }
                    if execution.iterations > 0 {
                        Text("\(execution.iterations) iterations")
                    }
                    if let sc = execution.sliceCount, sc > 1 {
                        Text("\(sc) slices")
                    }
                    if execution.maxRuntimeReached ?? false {
                        Text("max runtime")
                            .foregroundStyle(Color(hex: "f59e0b"))
                    }
                }
                .font(.custom("BricolageGrotesque-Regular", size: 11))
                .foregroundStyle(.white.opacity(0.25))
            }

            diagnosticsSection(
                diagnosticsPresent: diagnosticsPresent,
                executionId: diagnosticsExecutionId,
                status: diagnosticsStatus,
                durationMs: diagnosticsDurationMs,
                autoTags: autoTags,
                injectedSkills: injectedSkills
            )
        }
        .padding(12)
        .background(Color.white.opacity(0.02))
        .clipShape(RoundedRectangle(cornerRadius: 8))
        .overlay(
            RoundedRectangle(cornerRadius: 8)
                .strokeBorder(Color.white.opacity(0.04), lineWidth: 1)
        )
    }
}

// MARK: - Helpers

private func formatRelative(_ isoString: String) -> String {
    let formatter = ISO8601DateFormatter()
    formatter.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
    guard let date = formatter.date(from: isoString) ?? ISO8601DateFormatter().date(from: isoString) else {
        return isoString
    }

    let diff = Date().timeIntervalSince(date)
    if diff < 60 { return "Just now" }
    if diff < 3600 { return "\(Int(diff / 60))m ago" }
    if diff < 86400 { return "\(Int(diff / 3600))h ago" }
    if diff < 604800 { return "\(Int(diff / 86400))d ago" }

    let df = DateFormatter()
    df.dateFormat = "MMM d"
    return df.string(from: date)
}

private func formatDuration(_ ms: Int) -> String {
    if ms < 1000 { return "\(ms)ms" }
    return String(format: "%.1fs", Double(ms) / 1000.0)
}

// MARK: - Preview

#Preview {
    ScheduledTasksView()
        .preferredColorScheme(.dark)
}
