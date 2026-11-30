/* 2026-11-19 MCP 실제 실행 기록 (시연자 개인 계정)
   연동 센터의 미리보기는 데모 애니메이션이고, 이 파일은 같은 작업을 Claude가 MCP 커넥터로 시연자 개인 계정에서 '실제로' 실행한 기록이다.
   화면은 이 기록을 단계별로 다시 보여 주고(재생), 결과 링크를 누르면 시연자 계정에서 실제 결과가 열린다(다른 사람에겐 권한 없음으로 보임).
   개인정보: 이메일 주소·토큰은 넣지 않는다. 링크는 계정 이름이 들어가지 않는 주소만 쓴다.
   실행 시각: 2026-11-19 22:16 KST · 실행 주체: Claude (claude.ai 커넥터) · 모두 [EXPO DESK 테스트] 표시, 지워도 되는 항목
   2026-11-30: 서비스 이름이 ED:ITION으로 바뀌어 화면에 보이는 제목만 [ED:ITION 테스트]로 바꿨다. 11/19에 실제로 만들어진 항목(결과 링크가 여는 것)의 제목은 [EXPO DESK 테스트] 그대로다. */
window.MCP_LOG = {
  at: '2026-11-19 22:16',
  who: '시연자 개인 계정',
  by: 'Claude · MCP 커넥터',
  acts: {
    'gcal:sync': {
      app: 'gcal', server: 'Google Calendar MCP',
      calls: [
        { tool: 'list_calendars', in: { pageSize: 5 }, out: '캘린더 3개 확인 (기본 캘린더 사용)', ms: 640 },
        { tool: 'create_event', in: { summary: '[ED:ITION 테스트] 마감: 유선 인터넷 신청 (KTNET)', start: '2026-11-20', allDay: true, notificationLevel: 'NONE' }, out: 'status: confirmed · id tbpocek06…', ms: 910 },
        { tool: 'create_event', in: { summary: '[ED:ITION 테스트] 마감: 시공업체 온라인 작업신고 확인', start: '2026-11-23', allDay: true }, out: 'status: confirmed · id 6g2tj9lr…', ms: 880 },
        { tool: 'create_event', in: { summary: '[ED:ITION 테스트] 마감: 출입증 사전 등록', start: '2026-11-25', allDay: true }, out: 'status: confirmed · id 4kigki5q…', ms: 870 }
      ],
      result: '일정 3개가 시연자 캘린더에 들어갔어요 (11.20 · 11.23 · 11.25, 하루 종일, 알림 끔)',
      links: [{ t: '캘린더에서 11.20 보기', u: 'https://calendar.google.com/calendar/r/day/2026/11/20' }, { t: '11.23 보기', u: 'https://calendar.google.com/calendar/r/day/2026/11/23' }]
    },
    'notion:tasks': {
      app: 'notion', server: 'Notion MCP',
      calls: [
        { tool: 'notion-get-self', in: {}, out: '워크스페이스 1개 · 사용자 확인', ms: 520 },
        { tool: 'notion-create-pages', in: { creation_mode: 'draft', title: '[ED:ITION 테스트] 우리 회사 할 일 체크리스트', content: '할 일 6개(체크박스) + 공식 일정 3줄' }, out: '비공개 페이지 1개 생성', ms: 1340 }
      ],
      result: '비공개 노션 페이지가 만들어졌어요 (할 일 6개 · 겹치는 날 표시)',
      links: [{ t: '노션 페이지 열기', u: 'https://app.notion.com/p/41d890544af081f08132ff0ec28144f5' }]
    },
    'gmail:send': {
      app: 'gmail', server: 'Gmail MCP',
      calls: [
        { tool: 'list_labels', in: {}, out: '메일함 연결 확인', ms: 600 },
        { tool: 'create_draft', in: { subject: '[ED:ITION 테스트] 소싱인마켓 2026 부스 C-228 초청 안내', to: '(비워 둠)', body: '초청 문구 · 시연 시간 11:00 / 16:30' }, out: '임시보관함에 초안 1통 · 발송 안 함', ms: 1020 }
      ],
      result: 'Gmail 임시보관함에 초청 메일 초안이 생겼어요 (보내지 않음)',
      links: [{ t: 'Gmail 임시보관함 열기', u: 'https://mail.google.com/mail/#drafts' }]
    },
    'gdrive:docs': {
      app: 'gdrive', server: 'Google Drive MCP',
      calls: [
        { tool: 'list_recent_files', in: { pageSize: 1 }, out: '드라이브 연결 확인', ms: 700 },
        { tool: 'create_file', in: { title: '[ED:ITION 테스트] 제출 서류 보관함', mimeType: 'folder' }, out: '폴더 1개 생성', ms: 930 }
      ],
      result: '드라이브에 제출 서류 보관 폴더가 생겼어요',
      links: [{ t: '드라이브 폴더 열기', u: 'https://drive.google.com/drive/folders/1CrvkvHuYrXynRgSmj3cgQhQGf-RQYwhj' }]
    }
  }
};
