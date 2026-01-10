import Foundation

struct VideoAttachment: Identifiable, Codable, Equatable {
    let id: String
    let url: String
    let thumbnailUrl: String?
    let prompt: String?
    let duration: Double?
    let model: String?

    init(
        id: String = UUID().uuidString,
        url: String,
        thumbnailUrl: String? = nil,
        prompt: String? = nil,
        duration: Double? = nil,
        model: String? = nil
    ) {
        self.id = id
        self.url = url
        self.thumbnailUrl = thumbnailUrl
        self.prompt = prompt
        self.duration = duration
        self.model = model
    }

    var formattedDuration: String? {
        guard let dur = duration else { return nil }
        let minutes = Int(dur) / 60
        let seconds = Int(dur) % 60
        if minutes > 0 {
            return String(format: "%d:%02d", minutes, seconds)
        }
        return "\(seconds)s"
    }
}
