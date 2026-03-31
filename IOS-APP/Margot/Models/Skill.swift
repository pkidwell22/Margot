import Foundation

struct SkillSummary: Codable, Identifiable, Equatable, Hashable, Sendable {
    let name: String
    let description: String
    let path: String
    let lastModified: String?
    let hasScripts: Bool
    let hasReferences: Bool
    let archetype: String?
    let slashCommands: [String]?
    let triggers: [String]?
    let domains: [String]?
    let tags: [String]?
    let forceInject: Bool
    let availableOnly: Bool
    let ui: SkillUIMetadata?
    let agentTypes: [String]?

    var id: String { name }

    enum CodingKeys: String, CodingKey {
        case name, description, path, archetype, triggers, domains, tags, ui
        case lastModified = "last_modified"
        case hasScripts = "has_scripts"
        case hasReferences = "has_references"
        case slashCommands = "slash_commands"
        case forceInject = "force_inject"
        case availableOnly = "available_only"
        case agentTypes = "agent_types"
    }

    init(from decoder: Decoder) throws {
        let container = try decoder.container(keyedBy: CodingKeys.self)
        name = try container.decode(String.self, forKey: .name)
        description = try container.decode(String.self, forKey: .description)
        path = try container.decode(String.self, forKey: .path)
        lastModified = try container.decodeIfPresent(String.self, forKey: .lastModified)
        hasScripts = try container.decodeIfPresent(Bool.self, forKey: .hasScripts) ?? false
        hasReferences = try container.decodeIfPresent(Bool.self, forKey: .hasReferences) ?? false
        archetype = try container.decodeIfPresent(String.self, forKey: .archetype)
        slashCommands = try container.decodeIfPresent([String].self, forKey: .slashCommands)
        triggers = try container.decodeIfPresent([String].self, forKey: .triggers)
        domains = try container.decodeIfPresent([String].self, forKey: .domains)
        tags = try container.decodeIfPresent([String].self, forKey: .tags)
        forceInject = try container.decodeIfPresent(Bool.self, forKey: .forceInject) ?? false
        availableOnly = try container.decodeIfPresent(Bool.self, forKey: .availableOnly) ?? false
        ui = try container.decodeIfPresent(SkillUIMetadata.self, forKey: .ui)
        agentTypes = try container.decodeIfPresent([String].self, forKey: .agentTypes)
    }

    init(
        name: String,
        description: String,
        path: String = "",
        lastModified: String? = nil,
        hasScripts: Bool = false,
        hasReferences: Bool = false,
        archetype: String? = nil,
        slashCommands: [String]? = nil,
        triggers: [String]? = nil,
        domains: [String]? = nil,
        tags: [String]? = nil,
        forceInject: Bool = false,
        availableOnly: Bool = false,
        ui: SkillUIMetadata? = nil,
        agentTypes: [String]? = nil
    ) {
        self.name = name
        self.description = description
        self.path = path
        self.lastModified = lastModified
        self.hasScripts = hasScripts
        self.hasReferences = hasReferences
        self.archetype = archetype
        self.slashCommands = slashCommands
        self.triggers = triggers
        self.domains = domains
        self.tags = tags
        self.forceInject = forceInject
        self.availableOnly = availableOnly
        self.ui = ui
        self.agentTypes = agentTypes
    }
}

struct SkillUIMetadata: Codable, Equatable, Hashable, Sendable {
    let icon: String?
    let color: String?
    let summary: String?
}

struct SkillDetail: Codable, Sendable {
    let name: String
    let description: String
    let content: String
    let archetype: String?
    let slashCommands: [String]?
    let triggers: [String]?
    let domains: [String]?
    let tags: [String]?
    let allowedTools: [String]?
    let forceInject: Bool
    let availableOnly: Bool
    let agentTypes: [String]?

    enum CodingKeys: String, CodingKey {
        case name, description, content, archetype, triggers, domains, tags
        case slashCommands = "slash_commands"
        case allowedTools = "allowed_tools"
        case forceInject = "force_inject"
        case availableOnly = "available_only"
        case agentTypes = "agent_types"
    }

    init(from decoder: Decoder) throws {
        let container = try decoder.container(keyedBy: CodingKeys.self)
        name = try container.decode(String.self, forKey: .name)
        description = try container.decode(String.self, forKey: .description)
        content = try container.decode(String.self, forKey: .content)
        archetype = try container.decodeIfPresent(String.self, forKey: .archetype)
        slashCommands = try container.decodeIfPresent([String].self, forKey: .slashCommands)
        triggers = try container.decodeIfPresent([String].self, forKey: .triggers)
        domains = try container.decodeIfPresent([String].self, forKey: .domains)
        tags = try container.decodeIfPresent([String].self, forKey: .tags)
        allowedTools = try container.decodeIfPresent([String].self, forKey: .allowedTools)
        forceInject = try container.decodeIfPresent(Bool.self, forKey: .forceInject) ?? false
        availableOnly = try container.decodeIfPresent(Bool.self, forKey: .availableOnly) ?? false
        agentTypes = try container.decodeIfPresent([String].self, forKey: .agentTypes)
    }
}
