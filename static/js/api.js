/**
 * API 호출 래퍼
 */
async function fetchAPI(url, options) {
    options = options || {};
    var defaults = {
        headers: { 'Content-Type': 'application/json' }
    };
    var config = Object.assign({}, defaults, options);
    if (options.headers) {
        config.headers = Object.assign({}, defaults.headers, options.headers);
    }

    try {
        var response = await fetch(url, config);
        var data = await response.json();
        if (!response.ok) {
            throw new Error(data.error || '요청 처리 중 오류가 발생했습니다.');
        }
        return data;
    } catch (err) {
        if (err.name === 'TypeError') {
            throw new Error('서버와 연결할 수 없습니다.');
        }
        throw err;
    }
}
