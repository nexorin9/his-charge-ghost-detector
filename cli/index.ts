#!/usr/bin/env node

import { Command } from 'commander';
import chalk from 'chalk';
import ora from 'ora';
import { spawn } from 'child_process';
import * as path from 'path';

const program = new Command();

program
  .name('his-ghost')
  .description('HIS收费幽灵对冲检测器 - 用图异常检测算法识别跨科室收费对冲模式')
  .version('1.0.0')
  .option('-i, --input <path>', '输入收费数据文件（CSV/JSON）')
  .option('-o, --output <path>', '输出报告路径')
  .option('-f, --format <format>', '输出格式: html（默认）、json、csv', 'html')
  .option('--export-csv', '导出CSV格式异常记录', false)
  .option('-t, --threshold <amount>', '对冲金额阈值', '1000')
  .option('--min-amount <amount>', '最小对冲金额', '500')
  .option('--min-cycle-length <length>', '最小环长度', '3')
  .option('--parallel', '使用多进程并行检测（大规模图优化）', false)
  .option('--workers <num>', '并行检测的工作进程数', (val) => parseInt(val))
  .option('--sampled', '使用采样检测（大数据集优化）', false)
  .option('--sample-ratio <ratio>', '采样比例（0-1）', '0.3')
  .option('-v, --verbose', '详细输出模式（可重复: -v, -vv, -vvv）', (val, prev) => prev + 1, 0)
  .option('--show-graph', '显示图统计信息', false)
  .option('--show-progress', '显示处理进度', false)
  .parse(process.argv);

const options = program.opts();
const verboseLevel = options.verbose;

// 获取详细级别名称
function getVerboseLevelName(level: number): string {
  switch (level) {
    case 0: return '关闭';
    case 1: return '基本';
    case 2: return '详细';
    default: return '调试';
  }
}

// 打印详细级别信息
function printVerboseHeader(): void {
  if (verboseLevel > 0) {
    console.log(chalk.cyan('═'.repeat(60)));
    console.log(chalk.cyan('  详细输出模式: ') + chalk.yellow(getVerboseLevelName(verboseLevel)));
    console.log(chalk.cyan('═'.repeat(60)));
  }
}

// 打印图统计信息
function printGraphStats(stats: Record<string, any>): void {
  if (verboseLevel >= 2 || options.showGraph) {
    console.log(chalk.blue('\n📊 图统计信息:'));
    console.log(`   科室节点: ${chalk.green(stats.dept_count || 0)}`);
    console.log(`   收费项目节点: ${chalk.green(stats.charge_item_count || 0)}`);
    console.log(`   边数: ${chalk.green(stats.edge_count || 0)}`);
    console.log(`   总金额: ${chalk.yellow((stats.total_amount || 0).toFixed(2))} 元`);
  }
}

// 打印环检测统计
function printCycleStats(stats: Record<string, any>): void {
  if (verboseLevel >= 2 || options.showProgress) {
    console.log(chalk.blue('\n🔄 环检测统计:'));
    console.log(`   检测到环总数: ${chalk.green(stats.total_cycles || 0)}`);
    console.log(`   可疑对冲环: ${chalk.yellow(stats.hedge_cycles || 0)}`);
    console.log(`   环内总金额: ${chalk.yellow((stats.total_amount || 0).toFixed(2))} 元`);
    console.log(`   平均对冲评分: ${chalk.cyan((stats.avg_hedge_score || 0).toFixed(1))}`);
  }
}

// 打印异常分类统计
function printAnomalySummary(summary: Record<string, any>): void {
  if (verboseLevel >= 2 || options.showProgress) {
    console.log(chalk.blue('\n⚠️  异常分类统计:'));
    console.log(`   总异常数: ${chalk.green(summary.total_anomalies || 0)}`);
    const levels = summary.by_level || {};
    console.log(`   极高风险: ${chalk.red(levels.critical || 0)}`);
    console.log(`   高风险: ${chalk.yellow(levels.high || 0)}`);
    console.log(`   中等风险: ${chalk.cyan(levels.medium || 0)}`);
    console.log(`   低风险: ${chalk.blue(levels.low || 0)}`);
  }
}

// 解析Python输出中的统计信息
function parsePythonOutput(output: string): {
  graphStats?: Record<string, any>;
  cycleStats?: Record<string, any>;
  anomalySummary?: Record<string, any>;
} {
  const result: {
    graphStats?: Record<string, any>;
    cycleStats?: Record<string, any>;
    anomalySummary?: Record<string, any>;
  } = {};

  // 解析图统计信息块
  const graphMatch = output.match(/图构建完成:([\s\S]*?)(?=环检测|$)/);
  if (graphMatch) {
    const stats: Record<string, any> = {};
    const deptMatch = graphMatch[1].match(/科室节点:\s*(\d+)/);
    const chargeMatch = graphMatch[1].match(/收费项目节点:\s*(\d+)/);
    const edgeMatch = graphMatch[1].match(/边数:\s*(\d+)/);
    const amountMatch = graphMatch[1].match(/总金额:\s*([\d.]+)/);
    if (deptMatch) stats.dept_count = parseInt(deptMatch[1]);
    if (chargeMatch) stats.charge_item_count = parseInt(chargeMatch[1]);
    if (edgeMatch) stats.edge_count = parseInt(edgeMatch[1]);
    if (amountMatch) stats.total_amount = parseFloat(amountMatch[1]);
    if (Object.keys(stats).length > 0) result.graphStats = stats;
  }

  // 解析环检测统计块
  const cycleMatch = output.match(/环检测完成:([\s\S]*?)(?=异常分类|$)/);
  if (cycleMatch) {
    const stats: Record<string, any> = {};
    const totalMatch = cycleMatch[1].match(/检测到环总数:\s*(\d+)/);
    const hedgeMatch = cycleMatch[1].match(/可疑对冲环:\s*(\d+)/);
    const amountMatch = cycleMatch[1].match(/环内总金额:\s*([\d.]+)/);
    const scoreMatch = cycleMatch[1].match(/平均对冲评分:\s*([\d.]+)/);
    if (totalMatch) stats.total_cycles = parseInt(totalMatch[1]);
    if (hedgeMatch) stats.hedge_cycles = parseInt(hedgeMatch[1]);
    if (amountMatch) stats.total_amount = parseFloat(amountMatch[1]);
    if (scoreMatch) stats.avg_hedge_score = parseFloat(scoreMatch[1]);
    if (Object.keys(stats).length > 0) result.cycleStats = stats;
  }

  // 解析异常分类统计块
  const anomalyMatch = output.match(/异常分类完成:([\s\S]*?)(?=报告|$)/);
  if (anomalyMatch) {
    const summary: Record<string, any> = { by_level: {} };
    const totalMatch = anomalyMatch[1].match(/总异常数:\s*(\d+)/);
    const criticalMatch = anomalyMatch[1].match(/极高风险:\s*(\d+)/);
    const highMatch = anomalyMatch[1].match(/高风险:\s*(\d+)/);
    const mediumMatch = anomalyMatch[1].match(/中等风险:\s*(\d+)/);
    const lowMatch = anomalyMatch[1].match(/低风险:\s*(\d+)/);
    if (totalMatch) summary.total_anomalies = parseInt(totalMatch[1]);
    if (criticalMatch) summary.by_level.critical = parseInt(criticalMatch[1]);
    if (highMatch) summary.by_level.high = parseInt(highMatch[1]);
    if (mediumMatch) summary.by_level.medium = parseInt(mediumMatch[1]);
    if (lowMatch) summary.by_level.low = parseInt(lowMatch[1]);
    if (totalMatch) result.anomalySummary = summary;
  }

  return result;
}

async function runPythonAnalysis(): Promise<void> {
  const spinner = ora('正在启动Python分析引擎...').start();

  const pythonArgs: string[] = ['-m', 'his_charge_ghost'];

  if (options.input) {
    pythonArgs.push('--input', options.input);
  }
  if (options.output) {
    pythonArgs.push('--output', options.output);
  }
  if (options.format) {
    pythonArgs.push('--format', options.format);
  }
  if (options.exportCsv) {
    pythonArgs.push('--export-csv');
  }
  if (options.threshold) {
    pythonArgs.push('--threshold', options.threshold);
  }
  if (options.minAmount) {
    pythonArgs.push('--min-amount', options.minAmount);
  }
  if (options.minCycleLength) {
    pythonArgs.push('--min-cycle-length', options.minCycleLength);
  }
  if (options.parallel) {
    pythonArgs.push('--parallel');
  }
  if (options.workers) {
    pythonArgs.push('--workers', options.workers.toString());
  }
  if (options.sampled) {
    pythonArgs.push('--sampled');
  }
  if (options.sampleRatio) {
    pythonArgs.push('--sample-ratio', options.sampleRatio);
  }
  // 传递verbose给Python（Python端也会输出详细统计）
  if (verboseLevel > 0) {
    pythonArgs.push('--verbose');
  }

  // 收集所有输出用于解析
  let fullOutput = '';

  return new Promise((resolve, reject) => {
    const pythonProcess = spawn('python', pythonArgs, {
      stdio: 'pipe',
    });

    pythonProcess.stdout.on('data', (data: Buffer) => {
      const output = data.toString();
      fullOutput += output;

      if (verboseLevel >= 3) {
        // 调试模式：显示所有输出
        console.log(chalk.blue('[PY]'), output);
      } else if (verboseLevel >= 2) {
        // 详细模式：显示Python的verbose输出
        console.log(chalk.blue('[PY]'), output);
      } else if (verboseLevel === 1) {
        // 基本模式：只显示进度信息（从Python verbose输出中提取关键统计）
        if (output.includes('完成')) {
          process.stdout.write(chalk.blue('.'));
        }
      }
      // verboseLevel === 0: 完全静默Python stdout（spinner负责状态）
    });

    pythonProcess.stderr.on('data', (data: Buffer) => {
      const error = data.toString();
      // 错误信息始终显示
      console.error(chalk.red('[ERROR]'), error);
    });

    pythonProcess.on('close', (code: number) => {
      if (verboseLevel === 1) {
        console.log(); // 换行
      }

      if (code === 0) {
        // 在详细模式下解析并显示统计信息
        if (verboseLevel >= 2) {
          const parsed = parsePythonOutput(fullOutput);
          if (parsed.graphStats) printGraphStats(parsed.graphStats);
          if (parsed.cycleStats) printCycleStats(parsed.cycleStats);
          if (parsed.anomalySummary) printAnomalySummary(parsed.anomalySummary);
        }
        spinner.succeed('分析完成');
        resolve();
      } else {
        spinner.fail(`分析失败，退出码: ${code}`);
        reject(new Error(`Python process exited with code ${code}`));
      }
    });

    pythonProcess.on('error', (err: Error) => {
      spinner.fail('启动Python进程失败');
      reject(err);
    });
  });
}

async function main(): Promise<void> {
  try {
    // 显示verbose模式信息
    printVerboseHeader();

    if (!options.input) {
      console.log(chalk.yellow('提示: 请使用 --input 指定收费数据文件'));
      console.log(chalk.blue('示例: his-ghost --input data/sample/charges.csv'));
      if (verboseLevel > 0) {
        console.log(chalk.blue('\n详细级别说明:'));
        console.log('  -v    : 基本详细信息（显示进度点）');
        console.log('  -vv   : 详细输出（显示完整Python输出）');
        console.log('  -vvv  : 调试模式（显示所有输出）');
        console.log('  --show-graph   : 显示图统计信息');
        console.log('  --show-progress : 显示处理进度');
      }
      program.help();
      return;
    }

    // 显示输入信息
    if (verboseLevel >= 1) {
      console.log(chalk.blue('\n📂 输入文件: ') + chalk.green(options.input));
      console.log(chalk.blue('📤 输出路径: ') + chalk.green(options.output || './output/report.html'));
      console.log(chalk.blue('📋 输出格式: ') + chalk.green(options.format));
      if (verboseLevel >= 2) {
        console.log(chalk.blue('💰 阈值: ') + chalk.yellow(options.threshold));
        console.log(chalk.blue('📊 最小对冲金额: ') + chalk.yellow(options.minAmount));
        console.log(chalk.blue('🔄 最小环长度: ') + chalk.yellow(options.minCycleLength));
      }
    }

    await runPythonAnalysis();

    // 显示输出信息
    if (verboseLevel >= 1) {
      console.log(chalk.green('\n✅ 报告已生成: ') + chalk.underline(options.output || './output/report.html'));
    }
  } catch (error) {
    console.error(chalk.red('错误:'), error instanceof Error ? error.message : String(error));
    process.exit(1);
  }
}

main();
