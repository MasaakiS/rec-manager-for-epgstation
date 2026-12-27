# rec-manager-for-epgstation - AI Coding Agent Instructions

## 🎯 Project Overview

`rec-manager-for-epgstation` is a Flask-based web application for managing recordings from EPGStation (docker-mirakurun-epgstation). It provides a browser-based UI to list, search, delete, encode, and protect TV recordings.

**Key Tech Stack:**
- Backend: Python 3.7+ with Flask 3.0.0
- Frontend: Vanilla JavaScript with HLS.js and mpegts.js for video playback
- Video Formats: HLS streams and MPEG-TS support
- Text Processing: janome (Japanese tokenizer)

## 🏗️ Architecture & Data Flow

### Core Components

1. **Backend (app.py)** - Flask REST API
   - **Configuration**: Auto-detects EPGStation via YAML config (docker-mirakurun-epgstation) or config.json
   - **Config Flow**: `find_epgstation_config()` → `load_epgstation_config()` → `detect_epgstation_url()` → `load_config()`
   - **Default Port**: EPGStation API on `:8888`, web UI on `:5000`

2. **Frontend (static/)**
   - `index.html`: Main UI template
   - `analysis.html`: Keyword analysis window
   - `js/main.js`: Core functionality (1189 lines) - search, sort, delete, encode, protect operations
   - `js/common.js`: Shared utilities (HTML escape, file size formatting, modals)
   - `js/analysis.js`: Keyword analysis features

3. **Data Integration Points**
   - EPGStation REST API v2 (via `config['epgstation_url']`)
   - YAML config discovery from docker-mirakurun-epgstation
   - HLS stream proxying and MPEG-TS video playback

### Critical API Routes

| Route | Method | Purpose |
|-------|--------|---------|
| `/api/recorded` | GET | Fetch recording list (with offset/limit pagination) |
| `/api/recorded/<id>/delete` | DELETE | Delete single recording |
| `/api/recorded/batch-delete` | POST | Delete multiple recordings (checks protection status) |
| `/api/recorded/<id>/encode` | POST | Encode single recording with selected profile |
| `/api/recorded/batch-encode` | POST | Batch encode recordings |
| `/api/recorded/<id>/protect\|protect` | PUT | Toggle protection status |
| `/api/recorded/<id>/stream` | GET | Stream recording via HLS/MPEG-TS with format detection |
| `/api/recorded/<id>/playlist.m3u` | GET | Generate M3U playlist for HLS streams |
| `/api/config` | GET/POST | Read/update app configuration |
| `/api/encode/options` | GET | Fetch available encoding profiles from EPGStation |
| `/api/channels` | GET | Fetch channel list |
| `/api/analyze/keywords` | GET | Analyze recording titles using janome tokenizer |

## 🔧 Developer Workflows

### Running the Application

```bash
# Via script (recommended)
./start.sh

# Direct Python
python3 app.py

# The app auto-detects EPGStation config from ../docker-mirakurun-epgstation/epgstation/config/config.yml
# Falls back to config.json if YAML not found
```

### Common Tasks

**Add New API Endpoint:**
- Add route in app.py with Flask decorator `@app.route(path, methods=['GET'|'POST'|...])`
- Return `jsonify({'status': 'ok', ...})` for success, error code for failures
- Use consistent error handling: `try/except` with message field
- Proxy requests to EPGStation API use `requests.get/delete/put`

**Modify Frontend Logic:**
- Add event handlers in `main.js` (e.g., `document.addEventListener('DOMContentLoaded', ...)`)
- Use `loadRecorded()` to fetch data from `/api/recorded`
- Use `selectedIds` Set to track checkbox selections
- Call `showMessage(msg, type)` for user notifications

**Add Configuration Option:**
- Add key to `default_config` dict in `load_config()` 
- Update `config.json` structure (in repo root)
- Expose via `/api/config` endpoint if needed

### Important Conventions

1. **Error Handling**: All API responses follow `{status: 'ok'|'error', message?: string, ...data}`
2. **Protection Check**: Before deletion, verify `isProtected` status via GET before DELETE
3. **Pagination**: Use `offset` and `limit` params when fetching recordings (default limit: 100)
4. **URL Resolution**: `resolveEpgstationUrl()` in main.js handles local vs. remote EPGStation detection
5. **Japanese Text**: janome tokenizer used for keyword analysis; maintain UTF-8 encoding everywhere

## 📋 Key Code Patterns

### Recording Data Structure
```python
# From /api/recorded response
{
    'id': int,
    'name': str,  # Program title
    'description': str,
    'channelId': int,
    'channelName': str,
    'startAt': timestamp,
    'endAt': timestamp,
    'duration': int,
    'fileSize': int,
    'videoFiles': [{'name': str, 'type': 'encoded|ts', 'id': int, ...}],
    'fileFormat': str,  # 'MP4 (encoded)' or 'TS' extracted from videoFiles
    'isEncoding': bool,
    'isProtected': bool
}
```

### Frontend Data Management & Architecture

**Main.js (~1189 lines)** is organized into functional sections:

1. **Initialization Block (Lines ~1-50)**
   - `DOMContentLoaded` event handler - loads config, encode options, and recording list
   - `loadConfig()` - fetches `/api/config` and populates UI
   - `loadEncodeOptions()` - populates encode mode select dropdown
   - `loadRecorded()` - main data loading function from `/api/recorded`

2. **Search & Filter Logic (Lines ~100-300)**
   - `searchRecorded()` - filters recordedData by searchQuery using title/description matching
   - `clearSearch()` - resets search state and reloads data
   - Search query stored in global `searchQuery` variable
   - `filteredData` array updated after each search

3. **Sorting Logic (Lines ~300-450)**
   - `sortRecorded(sortMode)` - handles 5 sort modes:
     - `'date-desc'` / `'date-asc'` - by startAt timestamp
     - `'name-asc'` / `'name-desc'` - by program name
     - `'size-desc'` - by fileSize
     - `'channel-asc'` - by channelName
   - Updates `currentSort` global variable
   - Re-renders table after sorting

4. **Selection Management (Lines ~450-550)**
   - `toggleSelection(id)` - adds/removes from `selectedIds` Set
   - `selectAll()` / `deselectAll()` - batch checkbox operations
   - Checkboxes bounded to `selectedIds` state
   - Selection count displayed in UI

5. **Delete Operations (Lines ~550-700)**
   - `deleteRecorded(id)` - single delete with protection check
   - `batchDeleteRecorded()` - POST to `/api/recorded/batch-delete` with `{ids: [...]}`
   - Handles protected status (HTTP 403 response)
   - Reloads data and clears selections after success
   - Error handling distinguishes between protected and deletion errors

6. **Encode Operations (Lines ~700-900)**
   - `encodeRecorded(id, mode)` - POST to `/api/recorded/<id>/encode`
   - `batchEncodeRecorded()` - POST to `/api/recorded/batch-encode` with selected mode
   - Mode selected from dropdown populated by `loadEncodeOptions()`
   - Validates selection and mode before request
   - Shows progress/completion messages

7. **Protection Operations (Lines ~900-1050)**
   - `toggleProtect(id)` - PUT to `/api/recorded/<id>/protect`
   - `toggleUnprotect(id)` - PUT to `/api/recorded/<id>/unprotect`
   - `batchProtect()` / `batchUnprotect()` - batch toggle via `/api/recorded/batch-protect`
   - Updates `isProtected` flag in UI immediately
   - Reloads data after operation

8. **Playback & Streaming (Lines ~1050-1150)**
   - `playRecorded(id)` - opens video player modal
   - Detects HLS vs MPEG-TS via `/api/recorded/<id>/stream` Content-Type
   - Initializes HLS.js or mpegts.js player accordingly
   - `stopPlayback()` - cleanup for both player types
   - Handles video error states with user notification

9. **UI Rendering (Lines ~1150-1189)**
   - `renderRecordingTable()` - generates table HTML from `filteredData`
   - `escapeHtml()` calls for XSS prevention on all user data
   - Checkbox state managed by `selectedIds` Set
   - Dynamic class binding for protected/encoding status

**Global State Variables:**
```javascript
let recordedData = [];      // Full dataset from EPGStation API
let filteredData = [];      // After search/filter applied
let selectedIds = new Set(); // IDs of checked recordings
let currentSort = 'date-desc'; // Active sort mode
let searchQuery = '';       // Current search text
let encodeOptions = [];     // Available encode profiles
let config = {};            // App config from /api/config
let hls = null;             // HLS.js instance (null if MPEG-TS)
let mpegtsPlayer = null;    // mpegts.js instance (null if HLS)
```

### Batch Operations Pattern
- Send array of IDs in POST body: `{ids: [1, 2, 3, ...]}`
- Always verify protection status before batch delete (returned as HTTP 403)
- Return detailed results with success_count, error_count, protected_ids
- Frontend clears `selectedIds` Set and reloads data after batch operations

## 🎬 Playback & Streaming

- **MPEG-TS Support**: TS files streamed via `/api/videos/<video_file_id>` using mpegts.js
- **HLS Support**: Encoded files use HLS.js for playback
- **M3U Playlist**: Generated dynamically for HLS streams at `/api/recorded/<id>/playlist.m3u`
- **Video Proxy**: `/api/proxy/videos/<video_file_id>` routes video file access as fallback

## 🔍 Debugging & Client-Side Verification

### Using VSCode Chrome DevTools MCP

When debugging client-side issues, use VS Code's Chrome DevTools MCP for real-time inspection:

**1. Network Request Inspection**
```javascript
// View network requests and responses
mcp_chrome-devtoo_get_network_request()  // Get current selected request
mcp_chrome-devtoo_get_network_request(reqid)  // Get specific request by ID
```
- Check `/api/recorded` response structure (offset, limit, total fields)
- Verify POST body format for batch operations: `{ids: [...]}`
- Inspect HTTP status codes (403 for protected, 500 for errors)

**2. JavaScript Evaluation & Inspection**
```javascript
// Execute JS in browser context to inspect state
mcp_chrome-devtoo_evaluate_script(() => {
  return { recordedData, selectedIds, currentSort, searchQuery }
})
```
- Verify global state variables after operations
- Check `recordedData` array population after `loadRecorded()`
- Confirm `selectedIds` Set reflects checkbox selections
- Validate `filteredData` after search/sort

**3. Console Message Logging**
```javascript
// List all console messages for debugging
mcp_console_logging_tools  // View errors, warnings, debug logs
```
- Monitor `[DEBUG-INIT]` logs during page load
- Check for fetch errors or JSON parse failures
- Verify EPGStation connectivity issues

**4. Page Snapshot & Screenshots**
```javascript
// Capture page state for visual debugging
activate_snapshot_and_screenshot_tools
```
- Verify UI renders correctly with data
- Check modal states (player, delete confirmation, encode dialog)
- Confirm table sorting and selection highlighting

**5. DOM Inspection & Element Interaction**
```javascript
// Inspect DOM structure and test interactions
activate_element_interaction_tools
```
- Hover over elements to verify event handlers
- Click checkboxes to test selection state updates
- Test modal open/close functionality

### Common Debugging Scenarios

**Issue: Recording list not loading**
1. Check network request to `/api/recorded` (use `get_network_request`)
2. Verify EPGStation URL in config (should be in response from `/api/config`)
3. Inspect console for fetch errors (use `mcp_console_logging_tools`)
4. Evaluate `recordedData` to see if array is populated

**Issue: Batch delete failing**
1. Verify selected IDs in `selectedIds` Set (evaluate `selectedIds.size`)
2. Check POST body sent to `/api/recorded/batch-delete` (inspect network request)
3. Check if any recordings are protected (look for HTTP 403 in response)
4. Inspect `filteredData` to see protection status on each item

**Issue: Encode operation not working**
1. Verify encode options loaded from `/api/encode/options` (check network)
2. Confirm dropdown populated correctly (inspect encode-mode-select element)
3. Validate selected mode before POST (evaluate selected element value)
4. Check EPGStation has available encoding profiles

**Issue: Video playback not starting**
1. Check network request to `/api/recorded/<id>/stream` for Content-Type header
2. Verify Content-Type is either 'application/vnd.apple.mpegurl' (HLS) or 'video/mp2t' (MPEG-TS)
3. Inspect browser console for HLS.js or mpegts.js library errors
4. Verify video file exists in EPGStation (`videoFiles` array non-empty)

1. **isHalfWidth Parameter**: EPGStation API requires `isHalfWidth` query param for GET requests (even if unused)
2. **Protected Recordings**: Must be unprotected before deletion; check status first
3. **Encoding Check**: `isEncoding` flag must be verified before operations
4. **Config Path**: YAML discovery checks multiple paths; explicit path in config.json takes precedence
5. **Port Forwarding**: Local EPGStation access may fail remotely; use full hostname in config.json

## 📁 File Reference

- [app.py](app.py#L1-50) - Flask app initialization and config loading
- [static/js/main.js](static/js/main.js#L1-100) - Initialization, data loading, sorting
- [static/js/common.js](static/js/common.js) - Utilities (escapeHtml, formatFileSize)
- [config.json](config.json) - User-editable configuration
- [requirements.txt](requirements.txt) - Python dependencies
