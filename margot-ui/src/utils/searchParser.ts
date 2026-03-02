import { SearchResult } from '../types';
import { logger } from './logger';

/**
 * Parse search results from backend response format.
 * Backend format:
 * Search results for 'query':
 *
 * Title: ...
 * URL: ...
 * Snippet: ...
 *
 * ---
 *
 * Title: ...
 * URL: ...
 * Snippet: ...
 */
export const parseSearchResults = (content: string): SearchResult[] => {
  try {
    const results: SearchResult[] = [];
    
    // Validate input
    if (!content || typeof content !== 'string') {
      logger.warn('parseSearchResults: Invalid content input', typeof content);
      return results;
    }
    
    // Check if this looks like search results
    if (!content.includes('Search results for') && !content.includes('Title:') && !content.includes('URL:')) {
      return results;
    }

    // Split by separator (---)
    const sections = content.split(/---+/);
    
    sections.forEach((section, sectionIndex) => {
      try {
        // More flexible regex patterns
        const titleMatch = section.match(/Title:\s*(.+?)(?:\n|$)/m);
        const urlMatch = section.match(/URL:\s*(.+?)(?:\n|$)/m);
        // Match snippet that may span multiple lines until next separator or end
        const snippetMatch = section.match(/Snippet:\s*([\s\S]+?)(?:\n---|\n\n\n|$)/m);
        
        if (titleMatch && urlMatch) {
          const title = titleMatch[1].trim();
          let url = urlMatch[1].trim();
          let snippet = snippetMatch ? snippetMatch[1].trim() : '';
          
          // Remove trailing punctuation from URL
          url = url.replace(/[.,;!?]+$/, '');
          
          // Ensure URL has protocol
          if (url && !url.startsWith('http://') && !url.startsWith('https://')) {
            url = 'https://' + url;
          }
          
          // Clean up snippet - remove extra whitespace but preserve line breaks
          snippet = snippet.replace(/[ \t]+/g, ' ').replace(/\n{3,}/g, '\n\n').trim();
          
          // Only add if we have at least title and URL
          if (title && url) {
            results.push({
              title,
              url,
              snippet: snippet || 'No snippet available'
            });
          }
        }
      } catch (sectionError) {
        logger.error(`Failed to parse search result section ${sectionIndex}:`, sectionError);
        logger.debug('Section content:', section.substring(0, 200));
        // Continue processing other sections
      }
    });
    
    return results;
  } catch (error) {
    logger.error('Failed to parse search results:', error);
    logger.debug('Raw content (first 500 chars):', content?.substring(0, 500));
    return []; // Return empty array, don't crash
  }
};

/**
 * Check if content contains search results
 */
export const isSearchResult = (content: string): boolean => {
  try {
    if (!content || typeof content !== 'string') {
      return false;
    }
    return content.includes('Search results for') || 
           (content.includes('Title:') && content.includes('URL:'));
  } catch (error) {
    logger.error('Error checking if content is search result:', error);
    return false;
  }
};
