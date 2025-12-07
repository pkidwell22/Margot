import Foundation

struct ImageAttachment: Identifiable, Codable, Equatable {
    let id: String
    let url: String
    let prompt: String?
    let width: Int?
    let height: Int?

    init(
        id: String = UUID().uuidString,
        url: String,
        prompt: String? = nil,
        width: Int? = nil,
        height: Int? = nil
    ) {
        self.id = id
        self.url = url
        self.prompt = prompt
        self.width = width
        self.height = height
    }
}
