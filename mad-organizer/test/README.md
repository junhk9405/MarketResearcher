# mad-organizer 테스트/비교 실험

이 폴더는 “요약 방식 비교” 같은 실험용 스크립트를 둡니다.

## 비교: 문서별→회사요약 vs 원문통합→회사요약

아래 스크립트는 같은 회사에 대해 2가지 방식의 `company_summary` 결과를 만들어서 파일로 저장합니다.

- 방식 A: (현재 파이프라인) 문서별 요약 → 그 요약들을 합쳐 회사 요약 1회
- 방식 B: (실험) 여러 문서 원문을 한 번에 합쳐 회사 요약 1회

### 실행 예시

```powershell
cd C:\Users\user\AI_PJT\mad-organizer
python .\test\compare_company_summary.py --company-id 8065fb94b111 --limit-docs 6
```

원문 여러 문서를 “한 번에 합쳐서” 회사 요약만(B만) 만들기:

```powershell
python .\test\compare_company_summary.py --company-id 8065fb94b111 --limit-docs 6 --mode raw
```

드라이런(LLM 호출 없음, 결과 요약은 비어있음):

```powershell
python .\test\compare_company_summary.py --company-id 8065fb94b111 --limit-docs 6 --dry-run
```

또는(프로젝트 루트에 있는 래퍼 스크립트):

```powershell
cd C:\Users\user\AI_PJT\mad-organizer
python .\compare_company_summary.py --company-id 8065fb94b111 --limit-docs 6
```

### 결과 파일

- `mad-organizer/test/results/<company_id>_<timestamp>_compare.json`
- `mad-organizer/test/results/<company_id>_<timestamp>_A.json`
- `mad-organizer/test/results/<company_id>_<timestamp>_B.json`
