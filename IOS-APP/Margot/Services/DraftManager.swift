import Foundation

@MainActor
final class DraftManager {
    static let shared = DraftManager()

    private let defaults = UserDefaults.standard
    private let newConversationKey = "draft___new_conversation__"

    private init() {}

    private func key(for conversationId: String?) -> String {
        guard let conversationId else { return newConversationKey }
        return "draft_\(conversationId)"
    }

    func saveDraft(_ text: String, for conversationId: String?) {
        let k = key(for: conversationId)
        if text.isEmpty {
            defaults.removeObject(forKey: k)
        } else {
            defaults.set(text, forKey: k)
        }
    }

    func loadDraft(for conversationId: String?) -> String {
        defaults.string(forKey: key(for: conversationId)) ?? ""
    }

    func clearDraft(for conversationId: String?) {
        defaults.removeObject(forKey: key(for: conversationId))
    }

    /// Migrate draft from __new_conversation__ to a real conversation ID.
    /// Called when conversationId transitions from nil to a real UUID.
    func migrateDraft(to newConversationId: String) {
        let newConversationDraft = defaults.string(forKey: newConversationKey) ?? ""
        let realKey = "draft_\(newConversationId)"

        // Only write if __new_conversation__ has content AND the real key doesn't already
        if !newConversationDraft.isEmpty,
           (defaults.string(forKey: realKey) ?? "").isEmpty {
            defaults.set(newConversationDraft, forKey: realKey)
        }

        // Always clean up the new-conversation key
        defaults.removeObject(forKey: newConversationKey)
    }

    /// Clear draft for an explicit conversation ID (e.g. on delete)
    func clearDraftForConversation(_ conversationId: String) {
        defaults.removeObject(forKey: "draft_\(conversationId)")
    }
}
