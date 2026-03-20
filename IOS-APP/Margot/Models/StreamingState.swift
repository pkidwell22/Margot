import Foundation

/// Represents the current state of a streaming response
struct StreamingState: Equatable, Sendable {
    var content: String = ""
    var currentStatus: ToolStatus? = nil
    var images: [ImageAttachment] = []
    var searchImages: [SearchImage] = []
    var video: VideoAttachment? = nil
    var toolCalls: [LiveToolCall] = []
    var reasoningSegments: [ReasoningSegment] = []
    var isComplete: Bool = false
    var isInterrupted: Bool = false
    var doneReason: String? = nil
    var error: String? = nil
    var usageStats: UsageStats? = nil
    var modelId: String? = nil

    /// True until first content or status event received from backend
    /// Used for background task protection - don't cancel stream during initialization
    var isInitializing: Bool = true

    mutating func setLocalPending(detail: String) {
        currentStatus = ToolStatus(
            tool: "starting",
            status: .starting,
            detail: detail,
            timestamp: Date()
        )
    }

    mutating func appendContent(_ text: String) {
        isInitializing = false  // Backend is responding
        if currentStatus?.status == .starting {
            currentStatus = ToolStatus(
                tool: "generating",
                status: .generating,
                detail: "Writing response...",
                timestamp: Date()
            )
        }
        content += text
    }

    mutating func setStatus(_ status: String, detail: String?) {
        isInitializing = false  // Backend acknowledged
        let statusType: ToolStatus.ToolStatusType
        switch status {
        case "searching": statusType = .searching
        case "processing": statusType = .processing
        case "thinking": statusType = .thinking
        case "generating": statusType = .generating
        case "starting": statusType = .starting
        default: statusType = .running
        }

        currentStatus = ToolStatus(
            tool: status,
            status: statusType,
            detail: detail,
            timestamp: Date()
        )
    }

    mutating func clearStatus() {
        currentStatus = nil
    }

    mutating func addImages(_ newImages: [ImageAttachment]) {
        images.append(contentsOf: newImages)
    }

    mutating func addSearchImages(_ newImages: [SearchImage]) {
        searchImages.append(contentsOf: newImages)
    }

    mutating func setVideo(_ newVideo: VideoAttachment) {
        video = newVideo
    }

    mutating func complete(with usage: UsageStats? = nil, reason: String? = nil, model: String? = nil) {
        usageStats = usage
        doneReason = reason
        if let model { modelId = model }
        isComplete = true
        currentStatus = nil
    }

    mutating func interrupt() {
        isInterrupted = true
        isComplete = true
        currentStatus = nil
    }

    mutating func fail(with message: String) {
        error = message
        isComplete = true
        currentStatus = nil
    }

    // MARK: - Trace Handlers

    mutating func handleToolStart(_ payload: ToolStartPayload) {
        let flattened = flattenInputFull(payload.inputFull)
        let call = LiveToolCall(
            id: payload.callId, step: payload.step,
            toolName: payload.toolName, displayName: payload.displayName,
            category: payload.category, inputSummary: payload.inputSummary,
            inputFull: flattened, status: .running
        )
        toolCalls.append(call)
    }

    mutating func handleToolComplete(_ payload: ToolCompletePayload) {
        guard let idx = toolCalls.firstIndex(where: { $0.id == payload.callId }) else { return }
        toolCalls[idx].status = payload.status == "error" ? .error
            : (payload.status == "timeout" ? .timeout : .success)
        toolCalls[idx].durationMs = payload.durationMs
        toolCalls[idx].outputSummary = payload.outputSummary
    }

    mutating func handleToolError(_ payload: ToolErrorPayload) {
        guard let idx = toolCalls.firstIndex(where: { $0.id == payload.callId }) else { return }
        toolCalls[idx].status = .error
        toolCalls[idx].error = payload.error
        toolCalls[idx].errorType = payload.errorType
        toolCalls[idx].durationMs = payload.durationMs
    }

    mutating func handleReasoning(_ payload: ReasoningPayload) {
        if let idx = reasoningSegments.firstIndex(where: { $0.step == payload.step }) {
            reasoningSegments[idx].text = reasoningSegments[idx].text.isEmpty
                ? payload.text
                : reasoningSegments[idx].text + "\n" + payload.text
            reasoningSegments[idx].isPartial = payload.isPartial
        } else {
            reasoningSegments.append(ReasoningSegment(
                id: "reasoning-\(payload.step)",
                step: payload.step,
                text: payload.text,
                isPartial: payload.isPartial
            ))
        }
    }

    mutating func handleProviderReasoning(_ payload: ProviderReasoningPayload) {
        let step = payload.step ?? 0

        // Find or create segment for this step
        if let idx = reasoningSegments.firstIndex(where: { $0.step == step }) {
            // Append text from payload.text
            if let text = payload.text, !text.isEmpty {
                if reasoningSegments[idx].providerText.isEmpty {
                    reasoningSegments[idx].providerText = text
                } else {
                    reasoningSegments[idx].providerText += text
                }
            }

            // Append text from detail objects
            appendDetailText(from: payload.details, to: &reasoningSegments[idx].providerText)

            if payload.hasOpaque == true {
                reasoningSegments[idx].hasOpaque = true
            }

            // Check if provider reasoning passes meaningful threshold
            if !reasoningSegments[idx].providerUnlocked {
                reasoningSegments[idx].providerUnlocked = ReasoningHelpers.isMeaningfulProviderReasoning(
                    reasoningSegments[idx].providerText
                )
            }
        } else {
            // Create new segment
            var providerText = payload.text ?? ""
            appendDetailText(from: payload.details, to: &providerText)

            var seg = ReasoningSegment(
                id: "reasoning-\(step)",
                step: step,
                text: "",
                isPartial: payload.isPartial ?? true
            )
            seg.providerText = providerText
            seg.hasOpaque = payload.hasOpaque ?? false
            seg.providerUnlocked = ReasoningHelpers.isMeaningfulProviderReasoning(providerText)
            reasoningSegments.append(seg)
        }
    }

    /// Extract "text" and "summary" string fields from provider reasoning detail objects.
    /// Decodes as [String: AnyCodableValue] to handle mixed-type detail payloads.
    private func appendDetailText(from details: [RawJSON]?, to target: inout String) {
        guard let details else { return }
        for detail in details {
            guard let detailObj = detail.decode([String: AnyCodableValue].self) else { continue }

            if case .string(let reasoningText) = detailObj["text"], !reasoningText.isEmpty {
                if target.isEmpty {
                    target = reasoningText
                } else {
                    target += reasoningText
                }
            }
            if case .string(let summary) = detailObj["summary"], !summary.isEmpty {
                if target.isEmpty {
                    target = summary
                } else {
                    target += "\n" + summary
                }
            }
        }
    }

    mutating func handleStepStart(_ step: Int) {
        // step_start events are parsed but no accumulation needed —
        // step numbers are derived from tool calls and reasoning segments
    }

    mutating func handleStepComplete() {
        // step_complete events are parsed but no accumulation needed
    }

    private func flattenInputFull(_ input: [String: AnyCodableValue]?) -> [String: String] {
        guard let input else { return [:] }
        return input.reduce(into: [:]) { result, pair in
            result[pair.key] = pair.value.displayString
        }
    }
}
