import { describe, expect, it } from 'vitest'
import { parseMarkdown, splitRow } from './markdown'

describe('splitRow', () => {
  it('splits cells and keeps escaped pipes', () => {
    expect(splitRow('| R1 | eligibility | a \\| b | met | F1, F2 |')).toEqual([
      'R1',
      'eligibility',
      'a | b',
      'met',
      'F1, F2',
    ])
  })
  it('keeps an empty last cell', () => {
    expect(splitRow('| 2026-12-15 10:00:00 | 1 | call | apply | |')).toEqual([
      '2026-12-15 10:00:00',
      '1',
      'call',
      'apply',
      '',
    ])
  })
})

describe('parseMarkdown', () => {
  const md = [
    '# Application answers: call',
    '',
    'Exported on 2026-12-15 UTC.',
    '',
    '## Answers',
    '',
    '### What does your company do?',
    '',
    'We build a payments app. We have 350 merchants.',
    '',
    '_Edited by the founder._',
    '',
    '- R9: Pitch deck',
    '- R10: Financial statements',
    '',
    '| Id | Quote |',
    '| --- | --- |',
    '| R1 | Applicants \\| must register |',
    '',
  ].join('\n')

  it('reads headings, paragraphs, italics, lists and tables', () => {
    const blocks = parseMarkdown(md)
    expect(blocks.map((b) => b.type)).toEqual([
      'heading',
      'paragraph',
      'heading',
      'heading',
      'paragraph',
      'paragraph',
      'list',
      'table',
    ])
    expect(blocks[5]).toEqual({ type: 'paragraph', text: 'Edited by the founder.', italic: true })
    expect(blocks[6]).toEqual({ type: 'list', items: ['R9: Pitch deck', 'R10: Financial statements'] })
    expect(blocks[7]).toEqual({ type: 'table', head: ['Id', 'Quote'], rows: [['R1', 'Applicants | must register']] })
  })

  it('never produces markup: a script in a call stays text', () => {
    const [block] = parseMarkdown('<script>alert(1)</script> and **bold**')
    expect(block).toEqual({ type: 'paragraph', text: '<script>alert(1)</script> and **bold**', italic: false })
  })
})
