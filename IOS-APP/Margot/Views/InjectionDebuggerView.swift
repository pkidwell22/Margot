import SwiftUI

struct InjectionDebuggerView: View {
    @State private var task = ""
    @State private var agentType = "coordinator"
    @State private var url = ""
    @State private var result: DebugPartitionResponse?
    @State private var isLoading = false
    @State private var errorMessage: String?

    private let agentTypes = ["coordinator", "browser"]
    private let service = SkillsService.shared

    var body: some View {
        ScrollView {
            VStack(spacing: 16) {
                inputSection
                errorSection
                resultsSection
            }
            .padding(.horizontal, 16)
            .padding(.top, 8)
            .padding(.bottom, 24)
        }
        .background(Constants.UI.backgroundMain)
        .navigationTitle("Injection Debugger")
        .navigationBarTitleDisplayMode(.inline)
    }

    // MARK: - Input Section

    private var inputSection: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text("Task")
                .font(.system(size: 11, weight: .medium))
                .foregroundStyle(.white.opacity(0.35))

            taskEditor
            agentAndURLRow
            analyzeButton
        }
        .padding(16)
        .background(Color.white.opacity(0.03))
        .clipShape(RoundedRectangle(cornerRadius: 12))
        .overlay(
            RoundedRectangle(cornerRadius: 12)
                .strokeBorder(Color.white.opacity(0.06), lineWidth: 1)
        )
    }

    private var taskEditor: some View {
        TextEditor(text: $task)
            .font(.custom("BricolageGrotesque-Regular", size: 14))
            .foregroundStyle(.white.opacity(Constants.UI.textPrimary))
            .scrollContentBackground(.hidden)
            .frame(minHeight: 60, maxHeight: 80)
            .padding(8)
            .background(Color.white.opacity(0.04))
            .clipShape(RoundedRectangle(cornerRadius: 8))
            .overlay(
                RoundedRectangle(cornerRadius: 8)
                    .strokeBorder(Color.white.opacity(0.08), lineWidth: 1)
            )
    }

    private var agentAndURLRow: some View {
        HStack(spacing: 12) {
            VStack(alignment: .leading, spacing: 4) {
                Text("Agent Type")
                    .font(.system(size: 11, weight: .medium))
                    .foregroundStyle(.white.opacity(0.35))

                Picker("Agent Type", selection: $agentType) {
                    ForEach(agentTypes, id: \.self) { type in
                        Text(type.capitalized).tag(type)
                    }
                }
                .pickerStyle(.segmented)
            }

            VStack(alignment: .leading, spacing: 4) {
                Text("URL (optional)")
                    .font(.system(size: 11, weight: .medium))
                    .foregroundStyle(.white.opacity(0.35))

                TextField("https://...", text: $url)
                    .font(.system(size: 13))
                    .foregroundStyle(.white.opacity(Constants.UI.textPrimary))
                    .textFieldStyle(.plain)
                    .autocapitalization(.none)
                    .autocorrectionDisabled()
                    .keyboardType(.URL)
                    .padding(.horizontal, 8)
                    .padding(.vertical, 6)
                    .background(Color.white.opacity(0.04))
                    .clipShape(RoundedRectangle(cornerRadius: 6))
                    .overlay(
                        RoundedRectangle(cornerRadius: 6)
                            .strokeBorder(Color.white.opacity(0.08), lineWidth: 1)
                    )
            }
        }
    }

    private var analyzeButton: some View {
        let isEmpty = task.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
        return Button {
            analyze()
        } label: {
            HStack(spacing: 8) {
                if isLoading {
                    ProgressView()
                        .scaleEffect(0.7)
                        .tint(.white.opacity(0.5))
                }
                Text("Analyze")
                    .font(.custom("BricolageGrotesque-Medium", size: 15))
                    .foregroundStyle(.white.opacity(isEmpty ? 0.3 : 0.9))
            }
            .frame(maxWidth: .infinity)
            .padding(.vertical, 12)
            .background(isEmpty ? Color.white.opacity(0.03) : Color.blue.opacity(0.2))
            .clipShape(RoundedRectangle(cornerRadius: 10))
            .overlay(
                RoundedRectangle(cornerRadius: 10)
                    .strokeBorder(isEmpty ? Color.white.opacity(0.06) : Color.blue.opacity(0.3), lineWidth: 1)
            )
        }
        .disabled(isEmpty || isLoading)
    }

    // MARK: - Error & Results

    @ViewBuilder
    private var errorSection: some View {
        if let errorMessage {
            HStack(spacing: 8) {
                Image(systemName: "exclamationmark.triangle")
                    .font(.caption)
                    .foregroundStyle(.red.opacity(0.5))
                Text(errorMessage)
                    .font(.caption)
                    .foregroundStyle(.red.opacity(0.5))
                Spacer()
                Button("Retry") { analyze() }
                    .font(.caption)
                    .foregroundStyle(.white.opacity(0.5))
            }
            .padding(.horizontal, 4)
        }
    }

    @ViewBuilder
    private var resultsSection: some View {
        if let result {
            SummaryChipsView(result: result)

            DebugTierSection(
                title: "Inject", count: result.injectSkills.count,
                color: .green, skills: result.injectSkills
            )
            DebugTierSection(
                title: "Available", count: result.availableSkills.count,
                color: .orange, skills: result.availableSkills
            )
            DebugTierSection(
                title: "Ignored", count: result.ignoredSkills.count,
                color: .gray, skills: result.ignoredSkills, collapsible: true
            )
        }
    }

    private func analyze() {
        let trimmed = task.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else { return }

        isLoading = true
        errorMessage = nil

        Task {
            do {
                result = try await service.debugPartition(
                    task: trimmed,
                    agentType: agentType,
                    url: url.isEmpty ? nil : url
                )
            } catch {
                errorMessage = error.localizedDescription
            }
            isLoading = false
        }
    }
}

// MARK: - Summary Chips

private struct SummaryChipsView: View {
    let result: DebugPartitionResponse

    var body: some View {
        HStack(spacing: 8) {
            SummaryChip(label: "High", value: "\(result.highThreshold)")
            SummaryChip(label: "Low", value: "\(result.lowThreshold)")
            SummaryChip(label: "Budget", value: "\(result.injectTokensUsed)/\(result.injectBudget)")
            SummaryChip(label: "Candidates", value: "\(result.totalCandidates)")
        }
        .padding(12)
        .background(Color.white.opacity(0.03))
        .clipShape(RoundedRectangle(cornerRadius: 10))
        .overlay(
            RoundedRectangle(cornerRadius: 10)
                .strokeBorder(Color.white.opacity(0.06), lineWidth: 1)
        )
    }
}

private struct SummaryChip: View {
    let label: String
    let value: String

    var body: some View {
        VStack(spacing: 2) {
            Text(label)
                .font(.system(size: 9, weight: .medium))
                .foregroundStyle(.white.opacity(0.35))
            Text(value)
                .font(.system(size: 12, weight: .semibold).monospacedDigit())
                .foregroundStyle(.white.opacity(0.7))
        }
        .frame(maxWidth: .infinity)
    }
}

// MARK: - Tier Section

private struct DebugTierSection: View {
    let title: String
    let count: Int
    let color: Color
    let skills: [PartitionedSkillDebug]
    var collapsible: Bool = false

    @State private var showAll = false

    private var displaySkills: [PartitionedSkillDebug] {
        if collapsible && !showAll && skills.count > 10 {
            return Array(skills.prefix(10))
        }
        return skills
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            tierHeader
            tierContent
        }
        .padding(12)
        .background(color.opacity(0.03))
        .clipShape(RoundedRectangle(cornerRadius: 10))
        .overlay(
            RoundedRectangle(cornerRadius: 10)
                .strokeBorder(color.opacity(0.1), lineWidth: 1)
        )
    }

    private var tierHeader: some View {
        HStack(spacing: 6) {
            Circle()
                .fill(color.opacity(0.6))
                .frame(width: 6, height: 6)
            Text("\(title) (\(count))")
                .font(.system(size: 13, weight: .semibold))
                .foregroundStyle(.white.opacity(0.7))
            Spacer()
        }
        .padding(.horizontal, 4)
    }

    @ViewBuilder
    private var tierContent: some View {
        if skills.isEmpty {
            Text("No skills in this tier")
                .font(.caption)
                .foregroundStyle(.white.opacity(0.3))
                .padding(.horizontal, 4)
                .padding(.vertical, 8)
        } else {
            ForEach(displaySkills) { skill in
                DebugSkillRow(skill: skill, tierColor: color)
            }

            if collapsible && !showAll && skills.count > 10 {
                Button {
                    withAnimation(Constants.Animation.standard) {
                        showAll = true
                    }
                } label: {
                    Text("Show all \(skills.count)")
                        .font(.caption)
                        .foregroundStyle(.white.opacity(0.4))
                        .frame(maxWidth: .infinity)
                        .padding(.vertical, 8)
                }
            }
        }
    }
}

// MARK: - Skill Row

private struct DebugSkillRow: View {
    let skill: PartitionedSkillDebug
    let tierColor: Color
    @State private var isExpanded = false

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            skillHeader
            reasonChips
            reasonDetails
        }
        .padding(8)
        .background(Color.white.opacity(0.02))
        .clipShape(RoundedRectangle(cornerRadius: 6))
    }

    private var skillHeader: some View {
        Button {
            withAnimation(Constants.Animation.standard) {
                isExpanded.toggle()
            }
        } label: {
            HStack {
                Text(skill.name)
                    .font(.system(size: 13, weight: .medium))
                    .foregroundStyle(.white.opacity(0.8))
                    .lineLimit(1)

                Spacer()

                Text("score: \(skill.score)")
                    .font(.caption.monospacedDigit())
                    .foregroundStyle(.white.opacity(0.4))

                Image(systemName: "chevron.right")
                    .font(.system(size: 8, weight: .semibold))
                    .foregroundStyle(.white.opacity(0.2))
                    .rotationEffect(.degrees(isExpanded ? 90 : 0))
            }
        }
        .buttonStyle(.plain)
    }

    @ViewBuilder
    private var reasonChips: some View {
        if !skill.reasons.isEmpty {
            HStack(spacing: 4) {
                ForEach(skill.reasons.indices, id: \.self) { idx in
                    Text(skill.reasons[idx].kind)
                        .font(.system(size: 9, weight: .medium))
                        .foregroundStyle(.white.opacity(0.5))
                        .padding(.horizontal, 6)
                        .padding(.vertical, 2)
                        .background(tierColor.opacity(0.1))
                        .clipShape(Capsule())
                }

                if skill.forceInject {
                    Text("force")
                        .font(.system(size: 9, weight: .medium))
                        .foregroundStyle(.red.opacity(0.6))
                        .padding(.horizontal, 6)
                        .padding(.vertical, 2)
                        .background(Color.red.opacity(0.1))
                        .clipShape(Capsule())
                }
            }
        }
    }

    @ViewBuilder
    private var reasonDetails: some View {
        if isExpanded {
            VStack(alignment: .leading, spacing: 3) {
                ForEach(skill.reasons.indices, id: \.self) { idx in
                    DebugReasonRow(reason: skill.reasons[idx])
                }
            }
            .padding(.top, 4)
            .transition(.opacity)
        }
    }
}

private struct DebugReasonRow: View {
    let reason: SkillMatchReason

    var body: some View {
        HStack(alignment: .top, spacing: 6) {
            Text(reason.weight >= 0 ? "+\(reason.weight)" : "\(reason.weight)")
                .font(.caption2.monospacedDigit())
                .foregroundStyle(reason.weight >= 0 ? .green.opacity(0.5) : .red.opacity(0.5))
                .frame(width: 40, alignment: .trailing)

            Text(reason.detail)
                .font(.caption2)
                .foregroundStyle(.white.opacity(0.4))
                .lineLimit(2)
        }
    }
}
