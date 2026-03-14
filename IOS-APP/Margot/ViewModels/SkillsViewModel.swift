import Foundation
import os

@MainActor
@Observable
final class SkillsViewModel {
    private(set) var skills: [SkillSummary] = []
    private(set) var isLoading = false
    private(set) var loadError: String?

    private let service = SkillsService.shared

    func loadSkills() async {
        isLoading = true
        loadError = nil
        do {
            skills = try await service.fetchSkills()
        } catch {
            loadError = error.localizedDescription
            Logger.api.error("Failed to load skills: \(error.localizedDescription)")
        }
        isLoading = false
    }

    func slashLabel(for skill: SkillSummary) -> String {
        if let first = skill.slashCommands?.first?.trimmingCharacters(in: .whitespaces),
           !first.isEmpty {
            let command = first.hasPrefix("/") ? String(first.dropFirst()) : first
            return "/\(command)"
        }
        let kebab = skill.name
            .trimmingCharacters(in: .whitespaces)
            .lowercased()
            .replacingOccurrences(of: "[^a-z0-9]+", with: "-", options: .regularExpression)
            .trimmingCharacters(in: CharacterSet(charactersIn: "-"))
        return "/\(kebab)"
    }

    var groupedSkills: [(archetype: String, skills: [SkillSummary])] {
        groupAndSort(skills)
    }

    func filteredSkills(filter: String) -> [(archetype: String, skills: [SkillSummary])] {
        guard !filter.isEmpty else { return groupedSkills }
        let lowered = filter.lowercased()
        let filtered = skills.filter { skill in
            skill.name.lowercased().contains(lowered)
                || skill.description.lowercased().contains(lowered)
                || inferArchetype(for: skill).lowercased().contains(lowered)
                || skill.slashCommands?.contains(where: { $0.lowercased().contains(lowered) }) == true
        }
        return groupAndSort(filtered)
    }

    // MARK: - Private

    private func groupAndSort(_ items: [SkillSummary]) -> [(archetype: String, skills: [SkillSummary])] {
        let sorted = items.sorted { a, b in
            let orderA = archetypeOrder(inferArchetype(for: a))
            let orderB = archetypeOrder(inferArchetype(for: b))
            if orderA != orderB { return orderA < orderB }

            let scoreA = usefulnessScore(a)
            let scoreB = usefulnessScore(b)
            if scoreA != scoreB { return scoreA > scoreB }

            return a.name.localizedCaseInsensitiveCompare(b.name) == .orderedAscending
        }

        var groups: [(archetype: String, skills: [SkillSummary])] = []
        for skill in sorted {
            let arch = inferArchetype(for: skill)
            if let idx = groups.firstIndex(where: { $0.archetype == arch }) {
                groups[idx].skills.append(skill)
            } else {
                groups.append((archetype: arch, skills: [skill]))
            }
        }
        return groups
    }

    private func inferArchetype(for skill: SkillSummary) -> String {
        if let archetype = skill.archetype, !archetype.isEmpty {
            return archetype
        }
        if skill.agentTypes?.contains("browser") == true {
            return "browser"
        }
        if skill.name.contains("email")
            || skill.tags?.contains(where: {
                $0.range(of: "email|gmail|inbox|labels?", options: .regularExpression) != nil
            }) == true {
            return "email_labels"
        }
        if skill.tags?.contains(where: {
            $0.range(of: "analytics|ga4|gsc|gmc|report|pagespeed|marketing", options: .regularExpression) != nil
        }) == true || skill.name.contains("ga4") {
            return "marketing"
        }
        return "regular"
    }

    private func archetypeOrder(_ archetype: String) -> Int {
        switch archetype {
        case "regular": return 0
        case "browser": return 1
        case "marketing": return 2
        case "email_labels": return 3
        default: return 4
        }
    }

    private func usefulnessScore(_ skill: SkillSummary) -> Int {
        var score = 0
        if let commands = skill.slashCommands, !commands.isEmpty { score += 100 }
        if skill.forceInject { score += 25 }
        if !skill.availableOnly { score += 10 }
        return score
    }
}
